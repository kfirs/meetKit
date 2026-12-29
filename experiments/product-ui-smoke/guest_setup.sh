#!/usr/bin/env bash
# Sourced by the product smoke runners. No commands execute on source.
# Call only after the fresh, sole API35 emulator in the private namespace
# has been confirmed. No install or permission actions in these functions.
setup_prefix(){
  case "${MEETKIT_SETUP_MARKER_PREFIX:-PRODUCT_UI_CHILD}" in
    PRODUCT_UI_CHILD|PRODUCT_VIRTUAL_CAPTURE_CHILD) printf '%s' "${MEETKIT_SETUP_MARKER_PREFIX:-PRODUCT_UI_CHILD}";;
    *) return 1;;
  esac
}
setup_marker(){
  local prefix;prefix=$(setup_prefix) || return 1
  case "$1" in
    SHELL_UID|HOST_BOUNDARY|AIRPLANE|WIFI|DATA|PROOF_LINK|PROOF_ADDR4|PROOF_ADDR6|PROOF_ROUTE4|PROOF_ROUTE6|PROOF_AIRPLANE|PROOF_WIFI|PROOF_MOBILE|PROOF_SETTINGS|PROOF_NETWORK|INSTALL_VERIFY|REVOKE_MIC|REVOKE_NOTIFICATION|FONT|SCREEN_TIMEOUT|KEYGUARD|FINISH_STOP)
      printf '%s:SETUP_%s\n' "$prefix" "$1";;
    NAVIGATION)
      # Three-button profile applies only to the no-mic product UI journey.
      [[ "$prefix" == PRODUCT_UI_CHILD ]] || return 1
      printf '%s:SETUP_%s\n' "$prefix" "$1";;
    *) return 1;;
  esac
}
setup_hold(){
  # Only fixed internal enum arguments, never ADB output/interface names.
  local prefix;prefix=$(setup_prefix) || return 1
  printf '%s:HOLD_%s\n' "$prefix" "$1" >&2
  return 1
}
setup_step(){
  local stage=$1;shift
  setup_marker "$stage" || return 1
  "$@" >/dev/null || { setup_hold "$stage";return 1; }
}
setup_capture(){
  local stage=$1 path=$2;shift 2
  setup_marker "$stage" || return 1
  "$@" >"$path" || { setup_hold "$stage";return 1; }
}
setup_receipt(){
  # Capture successful stdout without mixing public markers into the receipt.
  local stage=$1;shift
  setup_marker "$stage" >&2 || return 1
  read_receipt "$@" || { setup_hold "$stage";return 1; }
}
guest_rootless_setup(){
  # No guest privilege transition. The host namespace is the egress boundary.
  setup_step SHELL_UID guest_shell_identity || return 1
  setup_step AIRPLANE adb_local shell cmd connectivity airplane-mode enable || return 1
  setup_step WIFI adb_local shell svc wifi disable || return 1
  setup_step DATA adb_local shell svc data disable || return 1
  setup_step SHELL_UID guest_shell_identity || return 1
}
guest_shell_identity(){
  local uid
  sole && uid=$(read_receipt adb_probe shell id -u) && [[ "$uid" == 2000 ]]
}

ui_emulator_exec(){
  # Exec replaces the async function child so $! remains the exact emulator
  # PID. Bash's implicit PWD/SHLVL/_ and any inherited fields are excluded.
  exec env -i HOME="$HOME" PATH="$PATH" ANDROID_HOME="$ANDROID_HOME" ANDROID_SDK_ROOT="$ANDROID_HOME" ANDROID_USER_HOME="$HOME" ANDROID_AVD_HOME="$ANDROID_AVD_HOME" QEMU_AUDIO_DRV=none PULSE_SERVER=unix:/nonexistent-meetmekit-ui-audio LANG=C.UTF-8 TMPDIR="$base/tmp" "$ANDROID_HOME/emulator/emulator" "$@"
}
