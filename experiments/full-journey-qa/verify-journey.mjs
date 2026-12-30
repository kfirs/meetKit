// Test-only cross-stage receipt verifier, no network, app access or capture.
// The producer must derive each value from independently observed actual state,
// not echo request parameters or substitute fixture claims. This is a contract
// check, not evidence that a complete native journey has executed.
export function verifyJourney(r) {
  const require = (ok, code) => { if (!ok) throw new Error(code); };
  const hex64 = s => typeof s === 'string' && /^[0-9a-f]{64}$/.test(s);
  const nonzeroHex = s => hex64(s) && /[1-9a-f]/.test(s);
  const uuid = s => typeof s === 'string' && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(s) && /[1-9a-f]/.test(s);
  const plain = x => x !== null && typeof x === 'object' && !Array.isArray(x) && Object.getPrototypeOf(x) === Object.prototype;
  const sameKeys = (o, keys) => plain(o) && Object.keys(o).sort().join('|') === keys.split('|').sort().join('|');
  require(sameKeys(r,'schema|mode|sha|apk|signer|capture|transcript|share|result|reopen|negative|cleanup'), 'RECEIPT_SCHEMA');
  require(r.schema === 1 && ['synthetic_protocol','actual_agent'].includes(r.mode), 'RECEIPT_MODE');
  require(typeof r.sha === 'string' && /^[0-9a-f]{40}$/.test(r.sha) && nonzeroHex(r.apk) && nonzeroHex(r.signer), 'BUILD_IDENTITY');
  const c = r.capture;
  require(sameKeys(c,'meeting|seal|manifest|source|normal_finish|actual_audio|mic_released') && uuid(c.meeting) && [c.seal,c.manifest,c.source].every(nonzeroHex) && c.normal_finish === true && c.actual_audio === true && c.mic_released === true, 'CAPTURE');
  const t = r.transcript;
  require(sameKeys(t,'meeting|seal|source|version|digest|model|runtime|language|actual_native|ready|critical_literals') &&
    [t.version,t.digest,t.model,t.runtime].every(nonzeroHex) && t.meeting===c.meeting && t.seal===c.seal &&
    t.source===c.source && t.language==='he' && t.actual_native===true && t.ready===true &&
    t.critical_literals===true, 'TRANSCRIPT');
  const s = r.share;
  require(sameKeys(s,'meeting|seal|version|digest|request|recipient|consent|scope|verified|retrieved') &&
    s.meeting===c.meeting && s.seal===c.seal && s.version===t.version && s.digest===t.digest &&
    uuid(s.request) && nonzeroHex(s.recipient) && s.consent===true && s.scope==='transcript_only' &&
    s.verified===true && s.retrieved===true, 'SHARE');
  const a=r.result;
  require(sameKeys(a,'meeting|seal|version|request|recipient|revision|digest|review_required|actual_analysis|confirmed') &&
    a.meeting===c.meeting && a.seal===c.seal && a.version===t.version &&
    a.request===s.request && a.recipient===s.recipient && nonzeroHex(a.revision) &&
    nonzeroHex(a.digest) && a.review_required===true && a.confirmed===true &&
    a.actual_analysis===(r.mode==='actual_agent'), 'RETURN');
  const q=r.reopen;
  require(sameKeys(q,'new_process|meeting|seal|source|manifest|transcript_version|transcript_digest|result_revision|result_digest|result_count') &&
    q.new_process===true && q.meeting===c.meeting && q.seal===c.seal && q.source===c.source && q.manifest===c.manifest &&
    q.transcript_version===t.version && q.transcript_digest===t.digest && q.result_revision===a.revision &&
    q.result_digest===a.digest && q.result_count===1, 'REOPEN');
  const neg='cancel_no_ready|mutation_denied|unconfirmed_share_denied|wrong_recipient_denied|wrong_meeting_denied|expired_denied|revoked_denied|raw_media_denied|retry_idempotent|conflict_denied|invalid_return_denied';
  require(sameKeys(r.negative,neg) && Object.values(r.negative).every(v=>v===true), 'NEGATIVE');
  require(sameKeys(r.cleanup,'inactive|source_unchanged|namespace_torn_down|no_unintended_network') && Object.values(r.cleanup).every(v=>v===true), 'CLEANUP');
  return r.mode==='actual_agent' ? 'F3_CONTRACT_MATCH' : 'F2_CONTRACT_MATCH';
}
