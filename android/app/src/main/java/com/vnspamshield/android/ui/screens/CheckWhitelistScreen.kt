package com.vnspamshield.android.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ContentPaste
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.Phone
import androidx.compose.material.icons.rounded.VerifiedUser
import androidx.compose.material.icons.rounded.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.vnspamshield.android.engine.VnPhoneParser
import com.vnspamshield.android.model.BlockedCallRecord
import com.vnspamshield.android.model.NumberCheckResult
import com.vnspamshield.android.model.PrefixRule
import com.vnspamshield.android.model.WhitelistEntry
import com.vnspamshield.android.ui.MainViewModel
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.launch

private val HistoryTimeFormatter: DateTimeFormatter =
    DateTimeFormatter.ofPattern("HH:mm · dd/MM/yyyy", Locale.forLanguageTag("vi-VN"))
        .withZone(ZoneId.systemDefault())

private data class SemanticTone(
    val content: Color,
    val container: Color,
    val border: Color,
)

@Composable
private fun rememberSemanticTones(): Map<String, SemanticTone> {
    val isDark = isSystemInDarkTheme()
    return remember(isDark) {
        if (isDark) {
            mapOf(
                "emerald" to SemanticTone(
                    content = Color(0xFF7DD3A2),
                    container = Color(0xFF15291E),
                    border = Color(0xFF2D5C41),
                ),
                "terracotta" to SemanticTone(
                    content = Color(0xFFFF8A70),
                    container = Color(0xFF341812),
                    border = Color(0xFF7A3224),
                ),
                "amber" to SemanticTone(
                    content = Color(0xFFFBBF24),
                    container = Color(0xFF2F230C),
                    border = Color(0xFF785113),
                ),
                "blue" to SemanticTone(
                    content = Color(0xFF93C5FD),
                    container = Color(0xFF142438),
                    border = Color(0xFF2B4D7A),
                ),
            )
        } else {
            mapOf(
                "emerald" to SemanticTone(
                    content = Color(0xFF2B5B3F),
                    container = Color(0xFFE9F4ED),
                    border = Color(0xFF97C9AA),
                ),
                "terracotta" to SemanticTone(
                    content = Color(0xFFC6361D),
                    container = Color(0xFFFDECE8),
                    border = Color(0xFFF1A190),
                ),
                "amber" to SemanticTone(
                    content = Color(0xFFB45309),
                    container = Color(0xFFFEF4DC),
                    border = Color(0xFFF2C265),
                ),
                "blue" to SemanticTone(
                    content = Color(0xFF1E5AA8),
                    container = Color(0xFFEBF3FC),
                    border = Color(0xFF9DC4F6),
                ),
            )
        }
    }
}

@Composable
fun CheckWhitelistScreen(
    viewModel: MainViewModel,
    modifier: Modifier = Modifier,
) {
    val snapshot by viewModel.snapshotFlow.collectAsStateWithLifecycle()
    val blockedHistory by viewModel.blockedHistoryFlow.collectAsStateWithLifecycle()

    val clipboardManager = LocalClipboardManager.current
    val focusManager = LocalFocusManager.current
    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()
    val tones = rememberSemanticTones()

    var testInput by rememberSaveable { mutableStateOf("") }
    var showAddDialog by rememberSaveable { mutableStateOf(false) }
    var showClearHistoryDialog by rememberSaveable { mutableStateOf(false) }
    var draftNumber by rememberSaveable { mutableStateOf("") }
    var draftNote by rememberSaveable { mutableStateOf("") }
    var addError by rememberSaveable { mutableStateOf<String?>(null) }

    val trimmedTestInput = testInput.trim()
    val checkResult = remember(trimmedTestInput, snapshot) {
        if (trimmedTestInput.isEmpty()) null else viewModel.evaluateNumber(trimmedTestInput)
    }

    val whitelistedNormalizedSet = remember(snapshot.whitelist) {
        snapshot.whitelist.mapNotNull { VnPhoneParser.normalizeSingleNumber(it.rawNumber) }.toSet()
    }

    fun showToast(message: String) {
        coroutineScope.launch {
            snackbarHostState.currentSnackbarData?.dismiss()
            snackbarHostState.showSnackbar(message)
        }
    }

    fun addNumberToWhitelistOneTap(rawNumber: String, note: String) {
        val error = viewModel.addWhitelist(rawNumber, note)
        if (error != null) {
            showToast(error)
        } else {
            showToast("Đã thêm $rawNumber vào danh sách Ngoại lệ.")
        }
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .imePadding(),
    ) {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 92.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            item(key = "header") {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "Kiểm tra & Ngoại lệ",
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.onBackground,
                        )
                        Text(
                            text = "Thử số nhanh & quản lý số được phép gọi",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    Spacer(modifier = Modifier.width(8.dp))
                    FilledTonalButton(
                        onClick = {
                            draftNumber = ""
                            draftNote = ""
                            addError = null
                            showAddDialog = true
                        },
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Add,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(4.dp))
                        Text(
                            text = "Thêm ngoại lệ",
                            maxLines = 1,
                            softWrap = false,
                        )
                    }
                }
            }

            // Section 1: Instant Live Tester
            item(key = "live_tester") {
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(18.dp),
                    colors = CardDefaults.cardColors(
                        containerColor = MaterialTheme.colorScheme.surface,
                    ),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Text(
                            text = "Kiểm tra số tức thì",
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.onSurface,
                        )

                        OutlinedTextField(
                            value = testInput,
                            onValueChange = { testInput = it },
                            modifier = Modifier.fillMaxWidth(),
                            singleLine = true,
                            label = { Text("Số điện thoại cần kiểm tra") },
                            placeholder = { Text("Ví dụ: 02489123456 hoặc +842489123456") },
                            leadingIcon = {
                                Icon(
                                    imageVector = Icons.Rounded.Phone,
                                    contentDescription = null,
                                )
                            },
                            trailingIcon = {
                                if (testInput.isNotEmpty()) {
                                    IconButton(onClick = { testInput = "" }) {
                                        Icon(
                                            imageVector = Icons.Rounded.Close,
                                            contentDescription = "Xóa số đang thử",
                                        )
                                    }
                                }
                            },
                            keyboardOptions = KeyboardOptions(
                                keyboardType = KeyboardType.Phone,
                                imeAction = ImeAction.Done,
                            ),
                            keyboardActions = KeyboardActions(
                                onDone = { focusManager.clearFocus() },
                            ),
                            shape = RoundedCornerShape(14.dp),
                        )

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            FilledTonalButton(
                                onClick = {
                                    val pasted = clipboardManager.getText()?.text?.trim().orEmpty()
                                    if (pasted.isEmpty()) {
                                        showToast("Clipboard chưa có số điện thoại để dán.")
                                    } else {
                                        testInput = pasted
                                        focusManager.clearFocus()
                                    }
                                },
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.ContentPaste,
                                    contentDescription = null,
                                    modifier = Modifier.size(16.dp),
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("Dán từ clipboard")
                            }

                            if (testInput.isNotEmpty()) {
                                TextButton(
                                    onClick = { testInput = "" },
                                ) {
                                    Text("Xóa")
                                }
                            }
                        }

                        if (checkResult == null) {
                            Surface(
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp),
                                color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
                            ) {
                                Row(
                                    modifier = Modifier.padding(12.dp),
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                    verticalAlignment = Alignment.Top,
                                ) {
                                    Icon(
                                        imageVector = Icons.Rounded.Info,
                                        contentDescription = null,
                                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                        modifier = Modifier.size(18.dp),
                                    )
                                    Text(
                                        text = "Nhập hoặc dán số điện thoại bất kỳ để kiểm tra ngay xem cuộc gọi sẽ bị chặn tự động hay được bảo vệ trong danh sách Ngoại lệ.",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                }
                            }
                        } else {
                            LiveResultCard(
                                result = checkResult,
                                tones = tones,
                                onAddToWhitelist = {
                                    addNumberToWhitelistOneTap(trimmedTestInput, "")
                                },
                            )
                        }
                    }
                }
            }

            // Section 2: Blocked Call History (Unique Android Feature)
            item(key = "history_header") {
                SectionTitleRow(
                    title = "Nhật ký cuộc gọi đã chặn",
                    countLabel = if (blockedHistory.isEmpty()) null else "${blockedHistory.size}",
                    trailingAction = {
                        if (blockedHistory.isNotEmpty()) {
                            TextButton(
                                onClick = { showClearHistoryDialog = true },
                                colors = ButtonDefaults.textButtonColors(
                                    contentColor = tones.getValue("terracotta").content,
                                ),
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.DeleteSweep,
                                    contentDescription = null,
                                    modifier = Modifier.size(18.dp),
                                )
                                Spacer(modifier = Modifier.width(4.dp))
                                Text("Xóa nhật ký")
                            }
                        }
                    },
                )
            }

            if (blockedHistory.isEmpty()) {
                item(key = "history_empty") {
                    EmptyStateCard(
                        icon = Icons.Rounded.History,
                        title = "Chưa ghi nhận cuộc gọi rác nào bị chặn",
                        subtitle = "Khi Android CallScreeningService từ chối cuộc gọi khớp đầu số chặn, số gọi, đầu số khớp và thời gian sẽ hiển thị tại đây.",
                    )
                }
            } else {
                itemsIndexed(
                    items = blockedHistory,
                    key = { index, record -> "history_${record.id}#$index" },
                ) { _, record ->
                    val candidateNumber = record.rawNumber.ifBlank { record.formattedE164 }
                    val normalized = remember(candidateNumber) {
                        VnPhoneParser.normalizeSingleNumber(candidateNumber)
                    }
                    val alreadyWhitelisted = normalized != null && whitelistedNormalizedSet.contains(normalized)

                    BlockedHistoryCard(
                        record = record,
                        alreadyWhitelisted = alreadyWhitelisted,
                        tones = tones,
                        onUnblockWhitelist = {
                            addNumberToWhitelistOneTap(candidateNumber, "Gỡ chặn từ nhật ký")
                        },
                    )
                }
            }

            // Section 3: Whitelist
            item(key = "whitelist_header") {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    SectionTitleRow(
                        title = "Danh sách Ngoại lệ",
                        countLabel = if (snapshot.whitelist.isEmpty()) null else "${snapshot.whitelist.size} số",
                        trailingAction = {
                            TextButton(
                                onClick = {
                                    draftNumber = ""
                                    draftNote = ""
                                    addError = null
                                    showAddDialog = true
                                },
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.Add,
                                    contentDescription = null,
                                    modifier = Modifier.size(18.dp),
                                )
                                Spacer(modifier = Modifier.width(4.dp))
                                Text("Thêm ngoại lệ")
                            }
                        },
                    )
                    Text(
                        text = "Các số ở đây được ưu tiên bỏ qua khi sàng lọc cuộc gọi, không bao giờ bị chặn nhầm.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            if (snapshot.whitelist.isEmpty()) {
                item(key = "whitelist_empty") {
                    EmptyStateCard(
                        icon = Icons.Rounded.VerifiedUser,
                        title = "Chưa có số ngoại lệ nào",
                        subtitle = "Thêm số ngân hàng, người thân hoặc shipper nằm trong đầu số đang chặn để giữ liên lạc.",
                        actionLabel = "+ Thêm ngoại lệ",
                        onAction = {
                            draftNumber = ""
                            draftNote = ""
                            addError = null
                            showAddDialog = true
                        },
                    )
                }
            } else {
                itemsIndexed(
                    items = snapshot.whitelist,
                    key = { index, entry -> "whitelist_${entry.id}#$index" },
                ) { _, entry ->
                    WhitelistRowCard(
                        entry = entry,
                        tones = tones,
                        onDelete = {
                            viewModel.deleteWhitelist(entry.id)
                            showToast("Đã xóa ${entry.rawNumber} khỏi Ngoại lệ.")
                        },
                    )
                }
            }
        }

        SnackbarHost(
            hostState = snackbarHostState,
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .padding(horizontal = 16.dp, vertical = 12.dp),
        )
    }

    if (showAddDialog) {
        AddWhitelistDialog(
            rawNumber = draftNumber,
            note = draftNote,
            errorMessage = addError,
            tones = tones,
            onRawNumberChange = {
                draftNumber = it
                addError = null
            },
            onNoteChange = { draftNote = it },
            onPaste = {
                val pasted = clipboardManager.getText()?.text?.trim().orEmpty()
                if (pasted.isNotEmpty()) {
                    draftNumber = pasted
                    addError = null
                } else {
                    addError = "Clipboard chưa có nội dung để dán."
                }
            },
            onDismiss = { showAddDialog = false },
            onSave = {
                val err = viewModel.addWhitelist(draftNumber, draftNote)
                if (err != null) {
                    addError = err
                } else {
                    showAddDialog = false
                    showToast("Đã thêm ${draftNumber.trim()} vào Ngoại lệ.")
                }
            },
        )
    }

    if (showClearHistoryDialog) {
        AlertDialog(
            onDismissRequest = { showClearHistoryDialog = false },
            title = { Text("Xóa nhật ký cuộc gọi đã chặn?") },
            text = {
                Text("Toàn bộ lịch sử cuộc gọi rác đã ghi nhận trong ứng dụng sẽ bị xóa. Danh sách đầu số chặn và Ngoại lệ không thay đổi.")
            },
            confirmButton = {
                Button(
                    onClick = {
                        viewModel.clearBlockedHistory()
                        showClearHistoryDialog = false
                        showToast("Đã xóa nhật ký cuộc gọi đã chặn.")
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Color(0xFFC6361D),
                        contentColor = Color.White,
                    ),
                ) {
                    Text("Xóa nhật ký")
                }
            },
            dismissButton = {
                TextButton(onClick = { showClearHistoryDialog = false }) {
                    Text("Hủy")
                }
            },
        )
    }
}

@Composable
private fun SectionTitleRow(
    title: String,
    countLabel: String?,
    trailingAction: @Composable () -> Unit = {},
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.weight(1f),
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onBackground,
            )
            if (countLabel != null) {
                Surface(
                    shape = CircleShape,
                    color = MaterialTheme.colorScheme.surfaceVariant,
                ) {
                    Text(
                        text = countLabel,
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                    )
                }
            }
        }
        trailingAction()
    }
}

@Composable
private fun LiveResultCard(
    result: NumberCheckResult,
    tones: Map<String, SemanticTone>,
    onAddToWhitelist: () -> Unit,
) {
    when (result) {
        is NumberCheckResult.Invalid -> {
            val tone = tones.getValue("amber")
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                color = tone.container,
                border = BorderStroke(1.dp, tone.border),
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Warning,
                            contentDescription = null,
                            tint = tone.content,
                        )
                        Text(
                            text = "Chưa nhận dạng được số",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            color = tone.content,
                        )
                    }
                    Text(
                        text = result.message,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                }
            }
        }

        is NumberCheckResult.Whitelisted -> {
            val tone = tones.getValue("emerald")
            val displayLabel = result.entry.note.ifBlank { result.entry.rawNumber }
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                color = tone.container,
                border = BorderStroke(1.dp, tone.border),
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalAlignment = Alignment.Top,
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.VerifiedUser,
                            contentDescription = null,
                            tint = tone.content,
                        )
                        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(
                                text = "Được phép gọi (Ngoại lệ: $displayLabel)",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold,
                                color = tone.content,
                            )
                            Text(
                                text = "Chuẩn E.164: ${VnPhoneParser.formatE164Display(result.normalizedE164)}",
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                    Text(
                        text = "Số này đã nằm trong danh sách Ngoại lệ nên VNSpamShield sẽ không chặn.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                }
            }
        }

        is NumberCheckResult.Blocked -> {
            val tone = tones.getValue("terracotta")
            val emeraldTone = tones.getValue("emerald")
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                color = tone.container,
                border = BorderStroke(1.dp, tone.border),
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalAlignment = Alignment.Top,
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Block,
                            contentDescription = null,
                            tint = tone.content,
                        )
                        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(
                                text = "SẼ BỊ CHẶN TỰ ĐỘNG",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold,
                                color = tone.content,
                            )
                            Text(
                                text = "Chuẩn E.164: ${VnPhoneParser.formatE164Display(result.normalizedE164)}",
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }

                    if (result.matchingRules.isNotEmpty()) {
                        Text(
                            text = "Đầu số khớp: ${result.matchingRules.joinToString(", ") { formatMatchingRule(it) }}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                    }

                    OutlinedButton(
                        onClick = onAddToWhitelist,
                        border = BorderStroke(1.dp, emeraldTone.border),
                        colors = ButtonDefaults.outlinedButtonColors(
                            containerColor = emeraldTone.container,
                            contentColor = emeraldTone.content,
                        ),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Add,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(
                            text = "Thêm số này vào Ngoại lệ",
                            fontWeight = FontWeight.SemiBold,
                        )
                    }
                }
            }
        }

        is NumberCheckResult.Allowed -> {
            val tone = tones.getValue("blue")
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                color = tone.container,
                border = BorderStroke(1.dp, tone.border),
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalAlignment = Alignment.Top,
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Info,
                            contentDescription = null,
                            tint = tone.content,
                        )
                        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(
                                text = "Không nằm trong danh sách chặn",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold,
                                color = tone.content,
                            )
                            Text(
                                text = "Chuẩn E.164: ${VnPhoneParser.formatE164Display(result.normalizedE164)}",
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                    Text(
                        text = "Cuộc gọi từ số này sẽ đổ chuông bình thường.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                }
            }
        }
    }
}

@Composable
private fun BlockedHistoryCard(
    record: BlockedCallRecord,
    alreadyWhitelisted: Boolean,
    tones: Map<String, SemanticTone>,
    onUnblockWhitelist: () -> Unit,
) {
    val terracotta = tones.getValue("terracotta")
    val emerald = tones.getValue("emerald")
    val displayNumber = record.rawNumber.ifBlank { record.formattedE164 }
    val formattedTime = remember(record.blockedAtIso) { formatBlockedTimestamp(record.blockedAtIso) }

    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surface,
        ),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.Top,
            ) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.weight(1f),
                ) {
                    Box(
                        modifier = Modifier
                            .size(36.dp)
                            .clip(CircleShape)
                            .background(terracotta.container),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Block,
                            contentDescription = null,
                            tint = terracotta.content,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(
                            text = displayNumber,
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            fontFamily = FontFamily.Monospace,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                        if (record.formattedE164.isNotBlank() && record.formattedE164 != displayNumber) {
                            Text(
                                text = record.formattedE164,
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }

                if (formattedTime.isNotBlank()) {
                    Text(
                        text = formattedTime,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            if (record.matchedRuleSummary.isNotBlank()) {
                val summaryText = if (record.matchedRuleSummary.startsWith("Khớp", ignoreCase = true)) {
                    record.matchedRuleSummary
                } else {
                    "Đầu số khớp: ${record.matchedRuleSummary}"
                }
                Text(
                    text = summaryText,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
            ) {
                if (alreadyWhitelisted) {
                    Surface(
                        shape = CircleShape,
                        color = emerald.container,
                        border = BorderStroke(1.dp, emerald.border),
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                            horizontalArrangement = Arrangement.spacedBy(5.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.CheckCircle,
                                contentDescription = null,
                                tint = emerald.content,
                                modifier = Modifier.size(14.dp),
                            )
                            Text(
                                text = "Đã trong Ngoại lệ",
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.SemiBold,
                                color = emerald.content,
                            )
                        }
                    }
                } else {
                    OutlinedButton(
                        onClick = onUnblockWhitelist,
                        border = BorderStroke(1.dp, emerald.border),
                        colors = ButtonDefaults.outlinedButtonColors(
                            containerColor = emerald.container,
                            contentColor = emerald.content,
                        ),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.VerifiedUser,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp),
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(
                            text = "Gỡ chặn (Ngoại lệ)",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun WhitelistRowCard(
    entry: WhitelistEntry,
    tones: Map<String, SemanticTone>,
    onDelete: () -> Unit,
) {
    val normalized = remember(entry.rawNumber) {
        VnPhoneParser.normalizeSingleNumber(entry.rawNumber)
    }
    val emerald = tones.getValue("emerald")
    val amber = tones.getValue("amber")

    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surface,
        ),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.weight(1f),
            ) {
                Box(
                    modifier = Modifier
                        .size(36.dp)
                        .clip(CircleShape)
                        .background(emerald.container),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.VerifiedUser,
                        contentDescription = null,
                        tint = emerald.content,
                        modifier = Modifier.size(18.dp),
                    )
                }

                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        text = entry.rawNumber,
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    if (normalized != null) {
                        Text(
                            text = VnPhoneParser.formatE164Display(normalized),
                            style = MaterialTheme.typography.bodySmall,
                            fontFamily = FontFamily.Monospace,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    } else {
                        Text(
                            text = "Số chưa đúng định dạng Việt Nam",
                            style = MaterialTheme.typography.bodySmall,
                            color = amber.content,
                        )
                    }
                    if (entry.note.isNotBlank()) {
                        Text(
                            text = entry.note,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }

            IconButton(onClick = onDelete) {
                Icon(
                    imageVector = Icons.Rounded.Delete,
                    contentDescription = "Xóa số ngoại lệ",
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun EmptyStateCard(
    icon: ImageVector,
    title: String,
    subtitle: String,
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null,
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surface,
        ),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp, vertical = 22.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(30.dp),
            )
            Text(
                text = title,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
                text = subtitle,
                style = MaterialTheme.typography.bodySmall,
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (actionLabel != null && onAction != null) {
                Spacer(modifier = Modifier.height(2.dp))
                FilledTonalButton(onClick = onAction) {
                    Text(actionLabel)
                }
            }
        }
    }
}

@Composable
private fun AddWhitelistDialog(
    rawNumber: String,
    note: String,
    errorMessage: String?,
    tones: Map<String, SemanticTone>,
    onRawNumberChange: (String) -> Unit,
    onNoteChange: (String) -> Unit,
    onPaste: () -> Unit,
    onDismiss: () -> Unit,
    onSave: () -> Unit,
) {
    val trimmed = rawNumber.trim()
    val normalizedPreview = remember(trimmed) {
        if (trimmed.isEmpty()) null else VnPhoneParser.normalizeSingleNumber(trimmed)
    }
    val emerald = tones.getValue("emerald")
    val amber = tones.getValue("amber")
    val terracotta = tones.getValue("terracotta")

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text(
                text = "Thêm số ngoại lệ",
                fontWeight = FontWeight.Bold,
            )
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                OutlinedTextField(
                    value = rawNumber,
                    onValueChange = onRawNumberChange,
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    label = { Text("Số điện thoại cần bảo vệ") },
                    placeholder = { Text("Ví dụ: 02489123456 hoặc +842489123456") },
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Phone,
                        imeAction = ImeAction.Next,
                    ),
                    trailingIcon = {
                        TextButton(onClick = onPaste) {
                            Text("Dán")
                        }
                    },
                    shape = RoundedCornerShape(12.dp),
                )

                if (trimmed.isNotEmpty()) {
                    if (normalizedPreview != null) {
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.CheckCircle,
                                contentDescription = null,
                                tint = emerald.content,
                                modifier = Modifier.size(16.dp),
                            )
                            Text(
                                text = "Chuẩn hóa: ${VnPhoneParser.formatE164Display(normalizedPreview)}",
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                                color = emerald.content,
                            )
                        }
                    } else {
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Warning,
                                contentDescription = null,
                                tint = amber.content,
                                modifier = Modifier.size(16.dp),
                            )
                            Text(
                                text = "Số điện thoại Việt Nam chưa đúng định dạng (10–11 số).",
                                style = MaterialTheme.typography.bodySmall,
                                color = amber.content,
                            )
                        }
                    }
                }

                OutlinedTextField(
                    value = note,
                    onValueChange = onNoteChange,
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    label = { Text("Ghi chú (tùy chọn)") },
                    placeholder = { Text("Ví dụ: Shipper quen, Ngân hàng, Người thân") },
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                    shape = RoundedCornerShape(12.dp),
                )

                if (!errorMessage.isNullOrBlank()) {
                    Surface(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(10.dp),
                        color = terracotta.container,
                        border = BorderStroke(1.dp, terracotta.border),
                    ) {
                        Row(
                            modifier = Modifier.padding(10.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Warning,
                                contentDescription = null,
                                tint = terracotta.content,
                                modifier = Modifier.size(16.dp),
                            )
                            Text(
                                text = errorMessage,
                                style = MaterialTheme.typography.bodySmall,
                                color = terracotta.content,
                            )
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = onSave,
                enabled = trimmed.isNotEmpty(),
            ) {
                Text("Lưu")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Hủy")
            }
        },
    )
}

private fun formatMatchingRule(rule: PrefixRule): String {
    return if (rule.note.isBlank()) {
        rule.rawInput
    } else {
        "${rule.rawInput} (${rule.note})"
    }
}

private fun formatBlockedTimestamp(iso: String): String {
    if (iso.isBlank()) return ""
    return try {
        HistoryTimeFormatter.format(Instant.parse(iso))
    } catch (_: Exception) {
        iso
    }
}
