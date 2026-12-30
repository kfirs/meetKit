#!/usr/bin/env bash
# Official Ubuntu Noble signed package only, before the isolated namespace.
# Reuse the separately reviewed official-source writer and bounded apt update.
pillow_candidate(){
  local source=$1 policy listing candidate="" line name version origin count=0 verified=0
  policy=$(timeout -k 2 8 /usr/bin/apt-cache -o "Dir::Etc::sourcelist=$source" -o Dir::Etc::sourceparts=- policy python3-pil 2>/dev/null) || return 1
  ((${#policy}<=32768)) || return 1
  while IFS= read -r line;do
    if [[ "$line" =~ ^[[:space:]]*Candidate:[[:space:]]+([0-9A-Za-z.+:~_-]+)$ ]];then candidate=${BASH_REMATCH[1]};count=$((count+1));fi
  done <<<"$policy"
  [[ "$count" == 1 && "$candidate" == *ubuntu* ]] || return 1
  listing=$(timeout -k 2 8 /usr/bin/apt-cache -o "Dir::Etc::sourcelist=$source" -o Dir::Etc::sourceparts=- madison python3-pil 2>/dev/null) || return 1
  ((${#listing}<=32768)) || return 1
  while IFS='|' read -r name version origin;do
    name=${name//[[:space:]]/};version=${version//[[:space:]]/}
    if [[ "$name" == python3-pil && "$version" == "$candidate" && "$origin" =~ ^[[:space:]]*https://(archive|security)\.ubuntu\.com/ubuntu/?[[:space:]]+noble(-updates|-security)?/(main|universe)[[:space:]]+amd64[[:space:]]+Packages[[:space:]]*$ ]];then verified=1;fi
  done <<<"$listing"
  ((verified==1)) || return 1
  printf '%s\n' "$candidate"
}
pillow_check(){
  local version=$1 status owner
  status=$(timeout -k 2 8 /usr/bin/dpkg-query -W -f='${Status}\t${Version}' python3-pil 2>/dev/null) || return 1
  [[ "$status" == "install ok installed"$'\t'"$version" ]] || return 1
  owner=$(timeout -k 2 8 /usr/bin/dpkg-query -S /usr/lib/python3/dist-packages/PIL/Image.py 2>/dev/null) || return 1
  [[ "$owner" == 'python3-pil: /usr/lib/python3/dist-packages/PIL/Image.py' || "$owner" == 'python3-pil:amd64: /usr/lib/python3/dist-packages/PIL/Image.py' ]] || return 1
  timeout -k 2 8 /usr/bin/python3 -I -c 'from PIL import Image, ImageDraw; assert Image.__file__=="/usr/lib/python3/dist-packages/PIL/Image.py"; assert Image.new("RGB",(2,2)).size==(2,2); assert hasattr(Image,"Exif")' >/dev/null 2>&1
}
pillow_setup_host(){
  local source=$1 candidate
  decoder_write_official_source "$source" || { echo 'PRODUCT_UI:HOLD_PILLOW_SOURCE';return 1; }
  decoder_update "$source" || { echo 'PRODUCT_UI:HOLD_PILLOW_UPDATE';return 1; }
  candidate=$(pillow_candidate "$source") || { echo 'PRODUCT_UI:HOLD_PILLOW_METADATA';return 1; }
  if ! pillow_check "$candidate";then
    timeout -k 5 120 sudo -n /usr/bin/apt-get -o "Dir::Etc::sourcelist=$source" -o Dir::Etc::sourceparts=- -o Acquire::AllowInsecureRepositories=false -o APT::Get::AllowUnauthenticated=false -o Acquire::Retries=1 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 -o DPkg::Lock::Timeout=15 -y --no-install-recommends --no-install-suggests --no-upgrade install "python3-pil=$candidate" >/dev/null 2>&1 || { echo 'PRODUCT_UI:HOLD_PILLOW_INSTALL';return 1; }
  fi
  pillow_check "$candidate" || { echo 'PRODUCT_UI:HOLD_PILLOW_VERIFY';return 1; }
  printf 'PRODUCT_UI:PILLOW_READY:%s\n' "$candidate"
}
