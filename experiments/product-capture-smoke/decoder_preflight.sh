#!/usr/bin/env bash
# Sourced only by reviewed capture runner; no install in private namespace.
# Actual execution restricted to the authorized disposable Ubuntu 24.04 host.
decoder_marker(){
  local prefix=$1 mark=$2
  case "$prefix" in PRODUCT_VIRTUAL_CAPTURE|PRODUCT_VIRTUAL_CAPTURE_CHILD) ;; *) return 1;;esac
  case "$mark" in DECODER_READY|DECODER_INSTALL_REQUIRED|HOLD_DECODER_SOURCE|HOLD_DECODER_UPDATE|HOLD_DECODER_METADATA|HOLD_DECODER_INSTALL|HOLD_DECODER_VERSION|HOLD_DECODER_BINARY|HOLD_DECODER_PACKAGE) echo "$prefix:$mark";; *) return 1;;esac
}
decoder_version_output(){ timeout -k 2 8 "/usr/bin/$1" -version 2>/dev/null; }
decoder_owner_output(){ timeout -k 2 8 /usr/bin/dpkg-query -S "/usr/bin/$1" 2>/dev/null; }
decoder_status_output(){ timeout -k 2 8 /usr/bin/dpkg-query -W -f='${Status}\t${Version}' ffmpeg 2>/dev/null; }
decoder_executable(){ [[ -x "/usr/bin/$1" && "$(command -v "$1")" == "/usr/bin/$1" ]]; }
decoder_package_version(){
  local status
  status=$(decoder_status_output) || return 1
  [[ "$status" =~ ^install\ ok\ installed$'\t'([0-9A-Za-z.+:~_-]+)$ ]] || return 1
  # Ubuntu package version; host runner is Ubuntu Noble. No unknown provider.
  [[ "${BASH_REMATCH[1]}" == *ubuntu* ]] || return 1
  printf '%s\n' "${BASH_REMATCH[1]}"
}
decoder_check(){
  local prefix=$1 required_version=${2:-} version upstream tool own out first
  for tool in ffmpeg ffprobe; do
    decoder_executable "$tool" || { decoder_marker "$prefix" HOLD_DECODER_BINARY;return 1; }
    own=$(decoder_owner_output "$tool") || { decoder_marker "$prefix" HOLD_DECODER_PACKAGE;return 1; }
    [[ "$own" == "ffmpeg: /usr/bin/$tool" || "$own" == "ffmpeg:amd64: /usr/bin/$tool" ]] || { decoder_marker "$prefix" HOLD_DECODER_PACKAGE;return 1; }
  done
  version=$(decoder_package_version) || { decoder_marker "$prefix" HOLD_DECODER_PACKAGE;return 1; }
  [[ -z "$required_version" || "$required_version" == "$version" ]] || { decoder_marker "$prefix" HOLD_DECODER_PACKAGE;return 1; }
  upstream=${version#*:}
  for tool in ffmpeg ffprobe; do
    # Read complete stdout and command status; no head/pipefail short read.
    out=$(decoder_version_output "$tool") || { decoder_marker "$prefix" HOLD_DECODER_VERSION;return 1; }
    ((${#out}<=16384)) || { decoder_marker "$prefix" HOLD_DECODER_VERSION;return 1; }
    first=${out%%$'\n'*}
    [[ "$first" == "$tool version $upstream" || "$first" == "$tool version $upstream "* ]] || { decoder_marker "$prefix" HOLD_DECODER_VERSION;return 1; }
  done
  ((${#version}<=64)) || { decoder_marker "$prefix" HOLD_DECODER_VERSION;return 1; }
  printf '%s:DECODER_VERSION:%s\n' "$prefix" "$version"
  decoder_marker "$prefix" DECODER_READY
}
decoder_write_official_source(){
  local source=$1
  [[ -r /usr/share/keyrings/ubuntu-archive-keyring.gpg ]] || return 1
  # Only official Ubuntu HTTPS Noble archive and security, signed distro keyring,
  # no repository changes to the runner's system source configuration.
  cat >"$source" <<'SOURCES'
Types: deb
URIs: https://archive.ubuntu.com/ubuntu/
Suites: noble noble-updates
Components: main universe
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg

Types: deb
URIs: https://security.ubuntu.com/ubuntu/
Suites: noble-security
Components: main universe
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
SOURCES
}
decoder_update(){
  local source=$1
  timeout -k 5 90 sudo -n /usr/bin/apt-get -o "Dir::Etc::sourcelist=$source" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=false -o APT::Update::Error-Mode=any -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false -o Acquire::Retries=1 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 update >/dev/null 2>&1
}
decoder_policy(){ timeout -k 2 8 /usr/bin/apt-cache -o "Dir::Etc::sourcelist=$1" -o Dir::Etc::sourceparts=- policy ffmpeg 2>/dev/null; }
decoder_madison(){ timeout -k 2 8 /usr/bin/apt-cache -o "Dir::Etc::sourcelist=$1" -o Dir::Etc::sourceparts=- madison ffmpeg 2>/dev/null; }
decoder_candidate(){
  local source=$1 policy listing candidate line name version origin count=0 verified=0
  policy=$(decoder_policy "$source") || return 1
  ((${#policy}<=32768)) || return 1
  candidate=""
  while IFS= read -r line;do
    if [[ "$line" =~ ^[[:space:]]*Candidate:[[:space:]]+([0-9A-Za-z.+:~_-]+)$ ]];then candidate=${BASH_REMATCH[1]};count=$((count+1));fi
  done <<<"$policy"
  [[ "$count" == 1 && "$candidate" == *ubuntu* ]] || return 1
  listing=$(decoder_madison "$source") || return 1
  ((${#listing}<=32768)) || return 1
  while IFS='|' read -r name version origin;do
    name=${name//[[:space:]]/};version=${version//[[:space:]]/}
    # apt-cache madison confirms exact candidate from one of the
    # HTTPS official signed Ubuntu Noble indexes, not an installed-only version.
    if [[ "$name" == ffmpeg && "$version" == "$candidate" && "$origin" =~ ^[[:space:]]*https://(archive|security)\.ubuntu\.com/ubuntu/?[[:space:]]+noble(-updates|-security)?/(main|universe)[[:space:]]+amd64[[:space:]]+Packages[[:space:]]*$ ]];then verified=1;fi
  done <<<"$listing"
  ((verified==1)) || return 1
  printf '%s\n' "$candidate"
}
decoder_install(){
  local source=$1 version=$2
  timeout -k 5 120 sudo -n /usr/bin/apt-get -o "Dir::Etc::sourcelist=$source" -o Dir::Etc::sourceparts=- -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false -o Acquire::Retries=1 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 -o DPkg::Lock::Timeout=15 -y --no-install-recommends --no-install-suggests --no-upgrade install "ffmpeg=$version" >/dev/null 2>&1
}
decoder_setup_host(){
  local source=$1 prefix=PRODUCT_VIRTUAL_CAPTURE candidate ready
  if ready=$(decoder_check "$prefix");then printf '%s\n' "$ready";return 0;fi
  decoder_marker "$prefix" DECODER_INSTALL_REQUIRED
  decoder_write_official_source "$source" || { decoder_marker "$prefix" HOLD_DECODER_SOURCE;return 1; }
  decoder_update "$source" || { decoder_marker "$prefix" HOLD_DECODER_UPDATE;return 1; }
  candidate=$(decoder_candidate "$source") || { decoder_marker "$prefix" HOLD_DECODER_METADATA;return 1; }
  decoder_install "$source" "$candidate" || { decoder_marker "$prefix" HOLD_DECODER_INSTALL;return 1; }
  hash -r
  decoder_check "$prefix" "$candidate"
}
