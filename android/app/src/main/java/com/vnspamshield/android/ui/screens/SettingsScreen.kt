package com.vnspamshield.android.ui.screens

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.OpenInNew
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.ContentPaste
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Notifications
import androidx.compose.material.icons.rounded.Restore
import androidx.compose.material.icons.rounded.Security
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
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
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.vnspamshield.android.screening.ScreeningRoleHelper
import com.vnspamshield.android.ui.MainViewModel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private data class SettingsPalette(
    val emeraldText: Color,
    val emeraldBg: Color,
    val emeraldBorder: Color,
    val terracottaText: Color,
    val terracottaBg: Color,
    val terracottaBorder: Color,
    val amberText: Color,
    val amberBg: Color,
    val amberBorder: Color,
)

@Composable
private fun rememberSettingsPalette(): SettingsPalette {
    val isDark = isSystemInDarkTheme()
    return remember(isDark) {
        if (isDark) {
            SettingsPalette(
                emeraldText = Color(0xFF7DD3A2),
                emeraldBg = Color(0xFF15291E),
                emeraldBorder = Color(0xFF2D5C41),
                terracottaText = Color(0xFFFF8A70),
                terracottaBg = Color(0xFF341812),
                terracottaBorder = Color(0xFF7A3224),
                amberText = Color(0xFFFBBF24),
                amberBg = Color(0xFF2F230C),
                amberBorder = Color(0xFF785113),
            )
        } else {
            SettingsPalette(
                emeraldText = Color(0xFF2B5B3F),
                emeraldBg = Color(0xFFE9F4ED),
                emeraldBorder = Color(0xFF97C9AA),
                terracottaText = Color(0xFFC6361D),
                terracottaBg = Color(0xFFFDECE8),
                terracottaBorder = Color(0xFFF1A190),
                amberText = Color(0xFFB45309),
                amberBg = Color(0xFFFEF4DC),
                amberBorder = Color(0xFFF2C265),
            )
        }
    }
}

@Composable
fun SettingsScreen(
    viewModel: MainViewModel,
    onRequestScreeningRole: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val snapshot by viewModel.snapshotFlow.collectAsStateWithLifecycle()
    val settings by viewModel.settingsFlow.collectAsStateWithLifecycle()
    val isRoleHeld by viewModel.isScreeningRoleHeld.collectAsStateWithLifecycle()

    val context = LocalContext.current
    val clipboardManager = LocalClipboardManager.current
    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()
    val palette = rememberSettingsPalette()

    val roleAvailable = remember(context) {
        ScreeningRoleHelper.isCallScreeningRoleAvailable(context)
    }

    var notificationPermissionGranted by remember {
        mutableStateOf(
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                ContextCompat.checkSelfPermission(
                    context,
                    Manifest.permission.POST_NOTIFICATIONS,
                ) == PackageManager.PERMISSION_GRANTED
            } else {
                true
            },
        )
    }

    val notificationPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { granted ->
        notificationPermissionGranted = granted
        if (!granted) {
            coroutineScope.launch {
                snackbarHostState.currentSnackbarData?.dismiss()
                snackbarHostState.showSnackbar("Chưa cấp quyền thông báo hệ thống; tính năng chặn cuộc gọi vẫn hoạt động bình thường.")
            }
        }
    }

    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner, context) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                notificationPermissionGranted = ContextCompat.checkSelfPermission(
                    context,
                    Manifest.permission.POST_NOTIFICATIONS,
                ) == PackageManager.PERMISSION_GRANTED
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
        }
    }

    var copiedJsonBanner by rememberSaveable { mutableStateOf(false) }
    var importSuccessBanner by rememberSaveable { mutableStateOf<String?>(null) }
    var showImportDialog by rememberSaveable { mutableStateOf(false) }
    var importText by rememberSaveable { mutableStateOf("") }
    var importError by rememberSaveable { mutableStateOf<String?>(null) }
    var showResetConfirmDialog by rememberSaveable { mutableStateOf(false) }

    LaunchedEffect(copiedJsonBanner) {
        if (copiedJsonBanner) {
            delay(2500L)
            copiedJsonBanner = false
        }
    }

    fun showFeedback(message: String) {
        coroutineScope.launch {
            snackbarHostState.currentSnackbarData?.dismiss()
            snackbarHostState.showSnackbar(message)
        }
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background),
    ) {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 92.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            item(key = "header") {
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        text = "Cài đặt",
                        style = MaterialTheme.typography.headlineSmall,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onBackground,
                    )
                    Text(
                        text = "Quyền chặn cuộc gọi Android, sao lưu JSON & tối ưu máy",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            // Section 1: Android CallScreening Role Status
            item(key = "section_role") {
                SettingsSectionCard(title = "Trạng thái Chặn cuộc gọi Android") {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.weight(1f),
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(38.dp)
                                    .clip(CircleShape)
                                    .background(if (isRoleHeld) palette.emeraldBg else palette.amberBg),
                                contentAlignment = Alignment.Center,
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.Shield,
                                    contentDescription = null,
                                    tint = if (isRoleHeld) palette.emeraldText else palette.amberText,
                                    modifier = Modifier.size(20.dp),
                                )
                            }
                            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                Text(
                                    text = "Quyền Sàng lọc cuộc gọi",
                                    style = MaterialTheme.typography.titleSmall,
                                    fontWeight = FontWeight.SemiBold,
                                    color = MaterialTheme.colorScheme.onSurface,
                                )
                                Text(
                                    text = if (roleAvailable) {
                                        "ROLE_CALL_SCREENING (Android 10+)"
                                    } else {
                                        "Thiết bị không hỗ trợ RoleManager trực tiếp"
                                    },
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        }

                        Spacer(modifier = Modifier.width(8.dp))

                        Surface(
                            shape = CircleShape,
                            color = if (isRoleHeld) palette.emeraldBg else palette.amberBg,
                            border = BorderStroke(
                                1.dp,
                                if (isRoleHeld) palette.emeraldBorder else palette.amberBorder,
                            ),
                        ) {
                            Text(
                                text = if (isRoleHeld) "Đã kích hoạt" else "Chưa bật",
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Bold,
                                color = if (isRoleHeld) palette.emeraldText else palette.amberText,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                            )
                        }
                    }

                    Text(
                        text = if (isRoleHeld) {
                            "VNSpamShield đang giữ vai trò Ứng dụng ID người gọi & chống spam mặc định. Các cuộc gọi khớp đầu số sẽ bị từ chối tự động trước khi đổ chuông."
                        } else {
                            "Cấp quyền Sàng lọc cuộc gọi (Caller ID & spam) để Android chuyển cuộc gọi đến qua bộ lọc đầu số offline của VNSpamShield."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )

                    Button(
                        onClick = {
                            if (isRoleHeld) {
                                showFeedback("VNSpamShield đã bật quyền Chặn cuộc gọi rác mặc định.")
                            } else {
                                onRequestScreeningRole()
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = if (isRoleHeld) {
                                MaterialTheme.colorScheme.primary
                            } else {
                                Color(0xFFC6361D)
                            },
                            contentColor = if (isRoleHeld) {
                                MaterialTheme.colorScheme.onPrimary
                            } else {
                                Color.White
                            },
                        ),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Security,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = "Kích hoạt Chặn cuộc gọi rác",
                            fontWeight = FontWeight.SemiBold,
                        )
                    }

                    OutlinedButton(
                        onClick = {
                            val opened = ScreeningRoleHelper.openFallbackDefaultAppsSettings(context)
                            if (!opened) {
                                showFeedback("Không thể mở trang Cài đặt ứng dụng mặc định trên thiết bị này.")
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Rounded.OpenInNew,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("Mở Cài đặt ứng dụng mặc định")
                    }
                }
            }

            // Section 2: Blocking Behavior Options
            item(key = "section_behavior") {
                SettingsSectionCard(title = "Tùy chọn khi chặn") {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(
                            modifier = Modifier
                                .weight(1f)
                                .padding(end = 12.dp),
                            verticalArrangement = Arrangement.spacedBy(2.dp),
                        ) {
                            Text(
                                text = "Thông báo im lặng khi vừa chặn số rác",
                                style = MaterialTheme.typography.bodyMedium,
                                fontWeight = FontWeight.Medium,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = "Hiển thị thông báo nhẹ (không rung/chuông) để bạn biết số rác vừa bị chặn.",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }

                        Switch(
                            checked = settings.notifyOnBlock,
                            onCheckedChange = { enabled ->
                                viewModel.updateSettings(settings.copy(notifyOnBlock = enabled))
                                if (enabled && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                                    val granted = ContextCompat.checkSelfPermission(
                                        context,
                                        Manifest.permission.POST_NOTIFICATIONS,
                                    ) == PackageManager.PERMISSION_GRANTED
                                    notificationPermissionGranted = granted
                                    if (!granted) {
                                        notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                                    }
                                }
                            },
                        )
                    }

                    if (settings.notifyOnBlock &&
                        Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                        !notificationPermissionGranted
                    ) {
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(12.dp),
                            color = palette.amberBg,
                            border = BorderStroke(1.dp, palette.amberBorder),
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 12.dp, vertical = 10.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Row(
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    modifier = Modifier.weight(1f),
                                ) {
                                    Icon(
                                        imageVector = Icons.Rounded.Notifications,
                                        contentDescription = null,
                                        tint = palette.amberText,
                                        modifier = Modifier.size(18.dp),
                                    )
                                    Text(
                                        text = "Chưa có quyền hiển thị thông báo trên Android 13+. Cuộc gọi rác vẫn bị chặn bình thường.",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurface,
                                    )
                                }
                                TextButton(
                                    onClick = {
                                        notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                                    },
                                ) {
                                    Text("Cấp quyền")
                                }
                            }
                        }
                    }

                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(
                            modifier = Modifier
                                .weight(1f)
                                .padding(end = 12.dp),
                            verticalArrangement = Arrangement.spacedBy(2.dp),
                        ) {
                            Text(
                                text = "Giữ lịch sử cuộc gọi đã chặn trong Nhật ký Điện thoại",
                                style = MaterialTheme.typography.bodyMedium,
                                fontWeight = FontWeight.Medium,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = "Khi tắt, số rác bị ẩn khỏi Nhật ký Điện thoại hệ thống nhưng vẫn xem được trong tab Kiểm tra & Ngoại lệ.",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }

                        Switch(
                            checked = settings.keepInSystemCallLog,
                            onCheckedChange = { enabled ->
                                viewModel.updateSettings(settings.copy(keepInSystemCallLog = enabled))
                            },
                        )
                    }
                }
            }

            // Section 3: JSON Backup & Sync with iPhone
            item(key = "section_json") {
                SettingsSectionCard(title = "Sao lưu & Đồng bộ JSON với iPhone") {
                    Text(
                        text = "Định dạng JSON dùng chung 100% với bản iPhone (Config/default_rules.json). Phiên bản hiện tại: #${snapshot.revision} · ${snapshot.rules.size} đầu số · ${snapshot.whitelist.size} ngoại lệ.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )

                    FilledTonalButton(
                        onClick = {
                            clipboardManager.setText(AnnotatedString(viewModel.exportJsonString()))
                            copiedJsonBanner = true
                            showFeedback("Đã sao chép cấu hình JSON vào Clipboard!")
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Icon(
                            imageVector = if (copiedJsonBanner) Icons.Rounded.CheckCircle else Icons.Rounded.ContentCopy,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = if (copiedJsonBanner) "Đã sao chép JSON cấu hình!" else "Sao chép JSON cấu hình",
                            fontWeight = FontWeight.SemiBold,
                        )
                    }

                    OutlinedButton(
                        onClick = {
                            val jsonPayload = viewModel.exportJsonString()
                            val sendIntent = Intent(Intent.ACTION_SEND).apply {
                                type = "text/plain"
                                putExtra(Intent.EXTRA_SUBJECT, "VNSpamShield default_rules.json")
                                putExtra(Intent.EXTRA_TEXT, jsonPayload)
                            }
                            try {
                                context.startActivity(
                                    Intent.createChooser(sendIntent, "Chia sẻ cấu hình JSON VNSpamShield"),
                                )
                            } catch (_: ActivityNotFoundException) {
                                showFeedback("Không tìm thấy ứng dụng chia sẻ phù hợp trên thiết bị.")
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Share,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("Chia sẻ JSON cấu hình")
                    }

                    OutlinedButton(
                        onClick = {
                            importText = ""
                            importError = null
                            showImportDialog = true
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Download,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("Nhập cấu hình từ JSON")
                    }

                    if (!importSuccessBanner.isNullOrBlank()) {
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(12.dp),
                            color = palette.emeraldBg,
                            border = BorderStroke(1.dp, palette.emeraldBorder),
                        ) {
                            Row(
                                modifier = Modifier.padding(12.dp),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.CheckCircle,
                                    contentDescription = null,
                                    tint = palette.emeraldText,
                                    modifier = Modifier.size(18.dp),
                                )
                                Text(
                                    text = importSuccessBanner.orEmpty(),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = palette.emeraldText,
                                )
                            }
                        }
                    }

                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)

                    OutlinedButton(
                        onClick = { showResetConfirmDialog = true },
                        modifier = Modifier.fillMaxWidth(),
                        border = BorderStroke(1.dp, palette.terracottaBorder),
                        colors = ButtonDefaults.outlinedButtonColors(
                            contentColor = palette.terracottaText,
                        ),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Restore,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("Khôi phục 5 đầu số mặc định")
                    }
                }
            }

            // Section 4: OEM Troubleshooting & Offline Privacy Badge
            item(key = "section_oem_privacy") {
                SettingsSectionCard(title = "Hướng dẫn cho Samsung, Xiaomi, OPPO, Vivo & Bảo mật") {
                    GuideStepRow(
                        number = "1",
                        title = "Bật Caller ID & spam app trong Ứng dụng mặc định",
                        detail = "Vào Cài đặt → Ứng dụng → Ứng dụng mặc định → Ứng dụng ID người gọi & chống spam (Caller ID & spam app) và chọn VNSpamShield.",
                    )
                    GuideStepRow(
                        number = "2",
                        title = "Tắt tối ưu pin cho VNSpamShield",
                        detail = "Trên Samsung, Xiaomi (MIUI/HyperOS), OPPO (ColorOS) và Vivo: mở Thông tin ứng dụng VNSpamShield → Pin → chọn Không hạn chế (Unrestricted) và bật Tự khởi chạy (Auto-start) để hệ thống không đóng dịch vụ sàng lọc nền.",
                    )
                    GuideStepRow(
                        number = "3",
                        title = "Kiểm tra nhanh và bảo vệ số quan trọng",
                        detail = "Mở tab Kiểm tra & Ngoại lệ để thử số bất kỳ trước hoặc dùng nút Gỡ chặn (Ngoại lệ) 1 chạm nếu cần giữ liên lạc với shipper, ngân hàng.",
                    )

                    Surface(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp),
                        color = palette.emeraldBg,
                        border = BorderStroke(1.dp, palette.emeraldBorder),
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 14.dp, vertical = 12.dp),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Lock,
                                contentDescription = null,
                                tint = palette.emeraldText,
                                modifier = Modifier.size(20.dp),
                            )
                            Text(
                                text = "100% Offline · Không xin quyền Internet · 0 byte dữ liệu rời máy",
                                style = MaterialTheme.typography.labelLarge,
                                fontWeight = FontWeight.Bold,
                                color = palette.emeraldText,
                            )
                        }
                    }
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

    if (showImportDialog) {
        ImportJsonDialog(
            jsonText = importText,
            errorMessage = importError,
            palette = palette,
            onJsonTextChange = {
                importText = it
                importError = null
            },
            onPaste = {
                val pasted = clipboardManager.getText()?.text.orEmpty()
                if (pasted.isNotBlank()) {
                    importText = pasted
                    importError = null
                } else {
                    importError = "Clipboard chưa có dữ liệu JSON để dán."
                }
            },
            onDismiss = { showImportDialog = false },
            onApply = {
                val err = viewModel.importJsonString(importText)
                if (err != null) {
                    importError = err
                } else {
                    showImportDialog = false
                    val updated = viewModel.snapshotFlow.value
                    importSuccessBanner =
                        "Đã nhập cấu hình JSON thành công (phiên bản #${updated.revision} · ${updated.rules.size} đầu số)."
                    showFeedback("Đã áp dụng cấu hình JSON mới.")
                }
            },
        )
    }

    if (showResetConfirmDialog) {
        AlertDialog(
            onDismissRequest = { showResetConfirmDialog = false },
            title = { Text("Khôi phục 5 đầu số mặc định?") },
            text = {
                Text("Danh sách đầu số chặn và ngoại lệ hiện tại sẽ được khôi phục về bộ 5 đầu số spam mặc định ban đầu (4.100.000 số). Nhật ký cuộc gọi đã chặn được giữ nguyên.")
            },
            confirmButton = {
                Button(
                    onClick = {
                        viewModel.resetToDefaults()
                        showResetConfirmDialog = false
                        importSuccessBanner = null
                        showFeedback("Đã khôi phục 5 đầu số mặc định.")
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Color(0xFFC6361D),
                        contentColor = Color.White,
                    ),
                ) {
                    Text("Khôi phục")
                }
            },
            dismissButton = {
                TextButton(onClick = { showResetConfirmDialog = false }) {
                    Text("Hủy")
                }
            },
        )
    }
}

@Composable
private fun SettingsSectionCard(
    title: String,
    content: @Composable () -> Unit,
) {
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
                text = title,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface,
            )
            content()
        }
    }
}

@Composable
private fun GuideStepRow(
    number: String,
    title: String,
    detail: String,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Box(
            modifier = Modifier
                .size(26.dp)
                .clip(CircleShape)
                .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.14f)),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = number,
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary,
            )
        }
        Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(3.dp),
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
                text = detail,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun ImportJsonDialog(
    jsonText: String,
    errorMessage: String?,
    palette: SettingsPalette,
    onJsonTextChange: (String) -> Unit,
    onPaste: () -> Unit,
    onDismiss: () -> Unit,
    onApply: () -> Unit,
) {
    val trimmed = jsonText.trim()

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text(
                text = "Nhập cấu hình từ JSON",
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
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = "Dán nội dung JSON (schemaVersion, rules, whitelist...)",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(onClick = onPaste) {
                        Icon(
                            imageVector = Icons.Rounded.ContentPaste,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp),
                        )
                        Spacer(modifier = Modifier.width(4.dp))
                        Text("Dán")
                    }
                }

                OutlinedTextField(
                    value = jsonText,
                    onValueChange = onJsonTextChange,
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 160.dp, max = 260.dp),
                    placeholder = { Text("{\n  \"schemaVersion\": 1,\n  \"rules\": [...]\n}") },
                    textStyle = TextStyle(
                        fontFamily = FontFamily.Monospace,
                        fontSize = 12.sp,
                    ),
                    shape = RoundedCornerShape(12.dp),
                )

                if (!errorMessage.isNullOrBlank()) {
                    Surface(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(10.dp),
                        color = palette.terracottaBg,
                        border = BorderStroke(1.dp, palette.terracottaBorder),
                    ) {
                        Row(
                            modifier = Modifier.padding(10.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.Top,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Warning,
                                contentDescription = null,
                                tint = palette.terracottaText,
                                modifier = Modifier.size(16.dp),
                            )
                            Text(
                                text = errorMessage,
                                style = MaterialTheme.typography.bodySmall,
                                color = palette.terracottaText,
                            )
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = onApply,
                enabled = trimmed.isNotEmpty(),
            ) {
                Text("Áp dụng")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Hủy")
            }
        },
    )
}
