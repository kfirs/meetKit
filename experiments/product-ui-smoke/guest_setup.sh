#!/usr/bin/env bash
# Sourced by the no-mic runner only. No commands execute on source.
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
    ROOT_REQUEST|ROOT_WAIT|ROOT_READY|AIRPLANE|WIFI|DATA|LINKS|LINK_PARSE|LINK_DOWN|ADDR4_FLUSH|ADDR6_FLUSH|ROUTE4_FLUSH|ROUTE6_FLUSH|UNROOT_REQUEST|UNROOT_WAIT|UNROOT_READY|PROOF_LINK|PROOF_ADDR4|PROOF_ADDR6|PROOF_ROUTE4|PROOF_ROUTE6|PROOF_AIRPLANE|PROOF_WIFI|PROOF_MOBILE|PROOF_SETTINGS|PROOF_NETWORK|REVOKE_MIC|REVOKE_NOTIFICATION|FONT|SCREEN_TIMEOUT|KEYGUARD|FINISH_STOP)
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
guest_adbd_transition(){
  local mode=$1 phase expected response waited=0 consecutive=0 uid
  case "$mode" in
    root) phase=ROOT;expected=0;;
    unroot) phase=UNROOT;expected=2000;;
    *) return 1;;
  esac
  setup_marker "${phase}_REQUEST" || return 1
  # Request exactly once. Success alone is not proof of daemon privilege.
  response=$(read_receipt adb_local "$mode") || { setup_hold "${phase}_REQUEST";return 1; }
  case "$mode:$response" in
    "root:restarting adbd as root"|"root:adbd is already running as root"|"unroot:restarting adbd as non root"|"unroot:adbd not running as root") ;;
    *) setup_hold "${phase}_RESPONSE";return 1;;
  esac
  setup_marker "${phase}_WAIT" || return 1
  # AOSP restarts adbd after returning the acknowledgment. A transient
  # transport failure or old UID is not readiness; retry only read-only
  # probes, with six short attempts and two consecutive exact proofs.
  for _ in 1 2 3 4 5 6; do
    if adb_probe wait-for-device >/dev/null 2>&1; then
      waited=1
      if sole && uid=$(read_receipt adb_probe shell id -u) && [[ "$uid" == "$expected" ]]; then
        consecutive=$((consecutive+1))
        if ((consecutive>=2)); then setup_marker "${phase}_READY";return 0;fi
      else consecutive=0;fi
    else consecutive=0;fi
    sleep 1
  done
  if ((waited==0)); then setup_hold "${phase}_WAIT";else setup_hold "${phase}_PROOF";fi
  return 1
}
