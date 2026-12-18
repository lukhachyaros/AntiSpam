package com.vnspamshield.android.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.vnspamshield.android.data.ShieldRepository
import com.vnspamshield.android.engine.RangeEngine
import com.vnspamshield.android.model.BlockedCallRecord
import com.vnspamshield.android.model.BlockingSnapshot
import com.vnspamshield.android.model.EnginePlan
import com.vnspamshield.android.model.NumberCheckResult
import com.vnspamshield.android.model.ShieldSettings
import com.vnspamshield.android.model.SpamPreset
import com.vnspamshield.android.screening.ScreeningRoleHelper
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn

/**
 * Shared UI state holder bridging ShieldRepository, RangeEngine, and Android call-screening role status.
 */
class MainViewModel(application: Application) : AndroidViewModel(application) {

    private val repo: ShieldRepository = ShieldRepository.getInstance(
        application.applicationContext ?: application
    )

    val snapshotFlow: StateFlow<BlockingSnapshot> = repo.snapshotFlow

    val planFlow: StateFlow<EnginePlan> = snapshotFlow
        .map { RangeEngine.buildPlan(it) }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(5_000),
            initialValue = RangeEngine.buildPlan(repo.currentSnapshot())
        )

    val blockedHistoryFlow: StateFlow<List<BlockedCallRecord>> = repo.blockedHistoryFlow

    val settingsFlow: StateFlow<ShieldSettings> = repo.settingsFlow

    private val _isScreeningRoleHeld = MutableStateFlow(readScreeningRoleHeldSafely())
    val isScreeningRoleHeld: StateFlow<Boolean> = _isScreeningRoleHeld.asStateFlow()

    val presets: List<SpamPreset> = repo.presets

    fun refreshRoleStatus() {
        _isScreeningRoleHeld.value = readScreeningRoleHeldSafely()
    }

    fun evaluateNumber(raw: String): NumberCheckResult {
        return repo.evaluateIncomingNumber(raw)
    }

    fun addRule(rawInput: String, note: String, customDomesticLength: Int? = null): String? {
        return repo.addRule(rawInput, note, customDomesticLength)
    }

    fun addBulkRules(text: String): Triple<Int, Int, List<String>> {
        return repo.addBulkRules(text)
    }

    fun addPreset(preset: SpamPreset): Boolean {
        return repo.addPreset(preset)
    }

    fun toggleRule(ruleId: String) {
        repo.toggleRule(ruleId)
    }

    fun deleteRule(ruleId: String) {
        repo.deleteRule(ruleId)
    }

    fun resetToDefaults() {
        repo.resetToDefaults()
    }

    fun addWhitelist(rawNumber: String, note: String): String? {
        return repo.addWhitelist(rawNumber, note)
    }

    fun deleteWhitelist(entryId: String) {
        repo.deleteWhitelist(entryId)
    }

    fun clearBlockedHistory() {
        repo.clearBlockedHistory()
    }

    fun updateSettings(settings: ShieldSettings) {
        repo.updateSettings(settings)
    }

    fun exportJsonString(): String {
        return repo.exportJsonString()
    }

    fun importJsonString(json: String): String? {
        return repo.importJsonString(json)
    }

    private fun readScreeningRoleHeldSafely(): Boolean {
        return runCatching {
            val app = getApplication<Application>()
            ScreeningRoleHelper.isCallScreeningRoleHeld(app.applicationContext ?: app)
        }.getOrDefault(false)
    }
}
