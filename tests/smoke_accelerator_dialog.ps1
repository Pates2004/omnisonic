# Manual desktop smoke: actual native modal, driven only within its own process.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\desktop_launcher.ps1')
Add-Type -AssemblyName System.Windows.Forms

$script:LauncherPromptNeedsWindow = $true
function Read-Host { throw 'A hidden selection must not wait on console input.' }
$keyboard = [Windows.Forms.Form].GetMethod('ProcessDialogKey', [Reflection.BindingFlags]'Instance,NonPublic')
foreach ($scenario in @('choose', 'cancel', 'cancel-python')) {
    $state = [pscustomobject]@{ Seen=$false; Failure=$null }
    $timer = New-Object Windows.Forms.Timer
    $timer.Interval = 200
    $timer.add_Tick({
        $timer.Stop()
        $dialog = [Windows.Forms.Application]::OpenForms |
            Where-Object Text -eq 'OmniSonic - Launcher / Uruchamianie' | Select-Object -First 1
        try {
            if (-not $dialog -or -not $dialog.Visible -or -not $dialog.Modal) {
                throw 'Expected an actual visible modal form.'
            }
            $layout = $dialog.Controls[0]
            $description = $layout.GetControlFromPosition(0, 0)
            $list = $layout.GetControlFromPosition(0, 1)
            if (-not $description.ReadOnly -or -not $description.AccessibilityObject.Name -or
                -not $list.AccessibilityObject.Name -or $list.SelectedIndex -ne -1 -or
                $dialog.AcceptButton.Enabled) {
                throw 'The preview must be readable and must not preselect a device.'
            }
            $state.Seen = $true
            if ($scenario -eq 'choose') {
                $list.SelectedIndex = 1
                if (-not $dialog.AcceptButton.Enabled) { throw 'Selection did not enable the default action.' }
                $key = [Windows.Forms.Keys]::Enter
            } else {
                $key = [Windows.Forms.Keys]::Escape
            }
            if (-not $keyboard.Invoke($dialog, @($key))) { throw "The native form did not handle $key." }
        }
        catch {
            $state.Failure = $_.Exception
            if ($dialog) { $dialog.Close() }
        }
    }.GetNewClosure())
    try {
        $timer.Start()
        $choice = if ($scenario -eq 'cancel-python') {
            Select-FirstRunMode '' ([pscustomobject]@{display_name='Synthetic backend'})
        } else {
            Read-LauncherOptions 'Synthetic GPU options' @('First test device', 'Second test device')
        }
    }
    finally { $timer.Dispose() }
    if ($state.Failure) { throw $state.Failure }
    $expected = switch ($scenario) { 'choose' { 1 } 'cancel-python' { 'Cancelled' } default { -1 } }
    if (-not $state.Seen -or $choice -ne $expected) {
        throw "Dialog $scenario did not return $expected."
    }
}
'Launcher dialog smoke: hidden GPU/Python prompts, readable controls, Enter and Escape OK.'
