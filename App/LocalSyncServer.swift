import Foundation
import Network

/// Errors thrown while configuring or starting `LocalSyncServer`.
enum LocalSyncServerError: Error, LocalizedError {
    case invalidPort(UInt16)
    case listenerFailed(Error)
    case cancelledBeforeReady

    var errorDescription: String? {
        switch self {
        case .invalidPort(let port):
            return "Cổng đồng bộ nội bộ không hợp lệ: \(port)"
        case .listenerFailed(let error):
            return "Không thể khởi chạy máy chủ đồng bộ nội bộ: \(error.localizedDescription)"
        case .cancelledBeforeReady:
            return "Máy chủ đồng bộ nội bộ đã bị hủy trước khi sẵn sàng."
        }
    }
}

/// Ephemeral HTTP/1.1 server bound strictly to `127.0.0.1` so CallKit extensions can fetch
/// the latest serialized `BlockingSnapshot` during an in-app reload without App Groups.
final class LocalSyncServer {
    private final class ReadinessGate: @unchecked Sendable {
        private let lock = NSLock()
        private let semaphore = DispatchSemaphore(value: 0)
        private var didFinish = false
        private var capturedError: Error?

        func finish(error: Error?) {
            lock.lock()
            let shouldSignal = !didFinish
            if shouldSignal {
                didFinish = true
                capturedError = error
            }
            lock.unlock()
            if shouldSignal {
                semaphore.signal()
            }
        }

        func wait(timeoutMilliseconds: Int) -> Error? {
            _ = semaphore.wait(timeout: .now() + .milliseconds(timeoutMilliseconds))
            lock.lock()
            defer { lock.unlock() }
            return capturedError
        }
    }

    private let queue = DispatchQueue(label: "com.vnspamshield.localsync", qos: .userInitiated)
    private let lock = NSLock()

    private var listener: NWListener?
    private var activeConnections: [ObjectIdentifier: NWConnection] = [:]
    private var payloadData: Data = Data()
    private var ackedShardSet: Set<Int> = []

    /// Shard indices that requested `/snapshot.json?shard=<N>` during the current/last run.
    var ackedShards: Set<Int> {
        lock.lock()
        defer { lock.unlock() }
        return ackedShardSet
    }

    deinit {
        stop()
    }

    /// Starts listening on `127.0.0.1:<port>` and serves `payload` with `200 OK`.
    func start(payload: Data, port: UInt16 = SnapshotStore.localSyncPort) throws {
        stop()

        guard port > 0, let nwPort = NWEndpoint.Port(rawValue: port) else {
            throw LocalSyncServerError.invalidPort(port)
        }

        lock.lock()
        payloadData = payload
        ackedShardSet = []
        lock.unlock()

        let parameters = NWParameters.tcp
        parameters.allowLocalEndpointReuse = true
        // Bind strictly to IPv4 loopback; omit `on:` in NWListener(using:) so Network.framework
        // does not reject the redundant port specification with POSIX EINVAL.
        parameters.requiredLocalEndpoint = NWEndpoint.hostPort(
            host: .ipv4(.loopback),
            port: nwPort
        )

        let newListener = try NWListener(using: parameters)
        let readinessGate = ReadinessGate()

        newListener.stateUpdateHandler = { state in
            switch state {
            case .ready:
                readinessGate.finish(error: nil)
            case .failed(let error):
                readinessGate.finish(error: LocalSyncServerError.listenerFailed(error))
            case .cancelled:
                readinessGate.finish(error: LocalSyncServerError.cancelledBeforeReady)
            default:
                break
            }
        }

        newListener.newConnectionHandler = { [weak self] connection in
            self?.handleNewConnection(connection)
        }

        lock.lock()
        listener = newListener
        lock.unlock()

        newListener.start(queue: queue)

        if let errorToThrow = readinessGate.wait(timeoutMilliseconds: 800) {
            stop()
            throw errorToThrow
        }
    }

    /// Cancels the listener and tears down all active connections.
    func stop() {
        lock.lock()
        let currentListener = listener
        listener = nil
        let connections = Array(activeConnections.values)
        activeConnections.removeAll()
        lock.unlock()

        currentListener?.stateUpdateHandler = nil
        currentListener?.newConnectionHandler = nil
        currentListener?.cancel()

        for connection in connections {
            connection.stateUpdateHandler = nil
            connection.cancel()
        }
    }

    private func handleNewConnection(_ connection: NWConnection) {
        let key = ObjectIdentifier(connection)
        lock.lock()
        activeConnections[key] = connection
        lock.unlock()

        connection.stateUpdateHandler = { [weak self] state in
            switch state {
            case .failed, .cancelled:
                self?.removeConnection(key: key)
            default:
                break
            }
        }

        connection.start(queue: queue)
        receiveRequestHeader(on: connection, key: key, buffer: Data())
    }

    private func receiveRequestHeader(on connection: NWConnection, key: ObjectIdentifier, buffer: Data) {
        let maxHeaderBytes = 16_384
        connection.receive(minimumIncompleteLength: 1, maximumLength: 4_096) { [weak self] data, _, isComplete, error in
            guard let self else {
                connection.cancel()
                return
            }

            if error != nil {
                self.closeConnection(connection, key: key)
                return
            }

            var accumulated = buffer
            if let data, !data.isEmpty {
                accumulated.append(data)
            }

            if accumulated.count > maxHeaderBytes {
                self.closeConnection(connection, key: key)
                return
            }

            if self.containsHeaderTerminator(accumulated) || isComplete {
                if accumulated.isEmpty && isComplete {
                    self.closeConnection(connection, key: key)
                    return
                }
                self.processHTTPRequest(accumulated, on: connection, key: key)
                return
            }

            self.receiveRequestHeader(on: connection, key: key, buffer: accumulated)
        }
    }

    private func containsHeaderTerminator(_ data: Data) -> Bool {
        data.range(of: Data("\r\n\r\n".utf8)) != nil
            || data.range(of: Data("\n\n".utf8)) != nil
    }

    private func processHTTPRequest(_ requestData: Data, on connection: NWConnection, key: ObjectIdentifier) {
        let requestText = String(decoding: requestData, as: UTF8.self)
        if let shardIndex = parseShardIndex(fromHTTPRequest: requestText) {
            lock.lock()
            ackedShardSet.insert(shardIndex)
            lock.unlock()
        }

        lock.lock()
        let payloadSnapshot = payloadData
        lock.unlock()

        let header = "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: \(payloadSnapshot.count)\r\nConnection: close\r\n\r\n"
        var response = Data(header.utf8)
        response.append(payloadSnapshot)

        connection.send(
            content: response,
            contentContext: .finalMessage,
            isComplete: true,
            completion: .contentProcessed { [weak self] _ in
                self?.closeConnection(connection, key: key)
            }
        )
    }

    private func parseShardIndex(fromHTTPRequest request: String) -> Int? {
        guard let requestLine = request.split(whereSeparator: \.isNewline).first else {
            return nil
        }
        let parts = requestLine.split(whereSeparator: \.isWhitespace)
        guard parts.count >= 2, parts[0].uppercased() == "GET" else {
            return nil
        }
        let target = String(parts[1])
        guard let components = URLComponents(string: target),
              let shardValue = components.queryItems?.first(where: { $0.name == "shard" })?.value
        else {
            return nil
        }
        return Int(shardValue)
    }

    private func removeConnection(key: ObjectIdentifier) {
        lock.lock()
        activeConnections.removeValue(forKey: key)
        lock.unlock()
    }

    private func closeConnection(_ connection: NWConnection, key: ObjectIdentifier) {
        removeConnection(key: key)
        connection.stateUpdateHandler = nil
        connection.cancel()
    }
}
