package com.vnspamshield.android

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.VerifiedUser
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.core.content.ContextCompat
import com.vnspamshield.android.screening.ScreeningRoleHelper
import com.vnspamshield.android.ui.MainViewModel
import com.vnspamshield.android.ui.screens.CheckWhitelistScreen
import com.vnspamshield.android.ui.screens.RulesScreen
import com.vnspamshield.android.ui.screens.SettingsScreen
import com.vnspamshield.android.ui.theme.VnSpamShieldTheme

private data class BottomTabItem(
    val label: String,
    val icon: ImageVector,
)

class MainActivity : ComponentActivity() {

    private val viewModel: MainViewModel by viewModels()
    private var requestedNotificationsThisSession: Boolean = false

    private val notificationPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { _ ->
        // Optional permission: denial never blocks call screening or app usage.
    }

    private val roleRequestLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) { result ->
        viewModel.refreshRoleStatus()
        if (result.resultCode == Activity.RESULT_OK) {
            maybeRequestNotificationPermission()
        }
    }

    @OptIn(ExperimentalLayoutApi::class)
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        val tabs = listOf(
            BottomTabItem(
                label = "Đầu số chặn",
                icon = Icons.Rounded.Shield,
            ),
            BottomTabItem(
                label = "Kiểm tra & Ngoại lệ",
                icon = Icons.Rounded.VerifiedUser,
            ),
            BottomTabItem(
                label = "Cài đặt",
                icon = Icons.Rounded.Settings,
            ),
        )

        setContent {
            VnSpamShieldTheme {
                var selectedTabIndex by rememberSaveable { mutableIntStateOf(0) }

                Scaffold(
                    modifier = Modifier.fillMaxSize(),
                    containerColor = MaterialTheme.colorScheme.background,
                    bottomBar = {
                        NavigationBar(
                            containerColor = MaterialTheme.colorScheme.surface,
                        ) {
                            tabs.forEachIndexed { index, item ->
                                NavigationBarItem(
                                    selected = selectedTabIndex == index,
                                    onClick = { selectedTabIndex = index },
                                    icon = {
                                        Icon(
                                            imageVector = item.icon,
                                            contentDescription = item.label,
                                        )
                                    },
                                    label = {
                                        Text(
                                            text = item.label,
                                            style = MaterialTheme.typography.labelSmall,
                                            maxLines = 1,
                                            softWrap = false,
                                            overflow = TextOverflow.Ellipsis,
                                        )
                                    },
                                )
                            }
                        }
                    },
                ) { innerPadding ->
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(innerPadding)
                            .consumeWindowInsets(innerPadding),
                    ) {
                        when (selectedTabIndex) {
                            0 -> RulesScreen(
                                viewModel = viewModel,
                                onRequestScreeningRole = ::requestCallScreeningRole,
                            )

                            1 -> CheckWhitelistScreen(
                                viewModel = viewModel,
                            )

                            else -> SettingsScreen(
                                viewModel = viewModel,
                                onRequestScreeningRole = ::requestCallScreeningRole,
                            )
                        }
                    }
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        viewModel.refreshRoleStatus()
    }

    private fun requestCallScreeningRole() {
        val roleIntent = ScreeningRoleHelper.createRequestRoleIntent(this)
        if (roleIntent != null) {
            try {
                roleRequestLauncher.launch(roleIntent)
                return
            } catch (_: Throwable) {
                // Fall back to default apps settings on OEM ROMs lacking the role activity.
            }
        }
        viewModel.refreshRoleStatus()
        if (!ScreeningRoleHelper.isCallScreeningRoleHeld(this)) {
            ScreeningRoleHelper.openFallbackDefaultAppsSettings(this)
        }
    }

    private fun maybeRequestNotificationPermission() {
        if (requestedNotificationsThisSession) return
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
        if (!viewModel.settingsFlow.value.notifyOnBlock) return
        val alreadyGranted = ContextCompat.checkSelfPermission(
            this,
            Manifest.permission.POST_NOTIFICATIONS,
        ) == PackageManager.PERMISSION_GRANTED
        if (!alreadyGranted) {
            requestedNotificationsThisSession = true
            notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }
}
