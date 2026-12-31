package com.inpersonmeetkit.app;
/** Unregistered worker adapter. The verified owner host creates a fresh
 * disposable enrollment Client per explicitly requested operation after
 * authenticating the exact recipient/origin. No default client or endpoint. */
final class PairingSettingsClientAdapter implements PairingSettingsController.Remote {
    interface Factory {ConfiguredAgentEnrollment.Client fresh(String approvedOrigin,AgentTranscriptHandoff.Connection expected)throws Exception;}
    interface Operation {ConfiguredAgentEnrollment.Slot invoke(ConfiguredAgentEnrollment.Client client)throws Exception;}
    private final Factory factory;private final String origin;
    private final AgentTranscriptHandoff.Connection expected;private final PairingSettingsController.Gate gate;
    PairingSettingsClientAdapter(String approvedOrigin,AgentTranscriptHandoff.Connection expected,PairingSettingsController.Gate gate,Factory factory)throws Exception{
        origin=ServerOrigin.parse(approvedOrigin);this.expected=java.util.Objects.requireNonNull(expected);
        this.gate=java.util.Objects.requireNonNull(gate);this.factory=java.util.Objects.requireNonNull(factory);
    }
    private void current()throws Exception{if(!gate.current(expected,origin))throw new java.io.IOException("pairing_settings_unavailable");}
    private ConfiguredAgentEnrollment.Slot call(Operation operation)throws Exception{
        current();ConfiguredAgentEnrollment.Client client=factory.fresh(origin,expected);
        if(client==null)throw new java.io.IOException("pairing_settings_unavailable");
        try{
            if(!client.boundTo(origin,expected))throw new java.io.IOException("pairing_settings_unavailable");
            current();ConfiguredAgentEnrollment.Slot result=operation.invoke(client);current();return result;
        }finally{client.retire();}
    }
    public ConfiguredAgentEnrollment.Slot begin(long duration)throws Exception{return call(c->c.begin(duration,true));}
    public ConfiguredAgentEnrollment.Slot lookup(long duration)throws Exception{return call(c->c.lookup(duration));}
    public ConfiguredAgentEnrollment.Slot status(ConfiguredAgentEnrollment.Slot prior)throws Exception{return call(c->c.status(prior));}
    public ConfiguredAgentEnrollment.Slot confirm(ConfiguredAgentEnrollment.Slot prior)throws Exception{return call(c->c.confirm(prior,true));}
    public ConfiguredAgentEnrollment.Slot cancel(ConfiguredAgentEnrollment.Slot prior)throws Exception{return call(c->c.cancel(prior,true));}
    public ConfiguredAgentEnrollment.Slot cancelProposal(long duration)throws Exception{return call(c->c.cancelProposal(duration,true));}
}
