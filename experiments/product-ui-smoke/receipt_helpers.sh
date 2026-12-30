#!/usr/bin/env bash
# Give callers no parsed receipt at all unless the producing command succeeded.
# ADB CRLF is normalized only at line endings, not arbitrary embedded bytes.
read_receipt(){
  local output
  output=$("$@") || return 1
  printf '%s\n' "$output" | sed 's/\r$//'
}
