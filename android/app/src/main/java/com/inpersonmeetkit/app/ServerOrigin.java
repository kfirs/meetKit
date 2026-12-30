package com.inpersonmeetkit.app;
import java.net.URI;
import java.util.Locale;
final class ServerOrigin {
    static String parse(String input)throws Exception{
        URI u=new URI(input.trim());
        if(!"https".equalsIgnoreCase(u.getScheme())||u.getHost()==null||u.getUserInfo()!=null||u.getRawQuery()!=null||u.getRawFragment()!=null||!(u.getRawPath().isEmpty()||u.getRawPath().equals("/"))||u.getPort()>65535||u.getPort()==0)
            throw new IllegalArgumentException("Enter an HTTPS server origin without a path.");
        return u.getScheme().toLowerCase(Locale.ROOT)+"://"+u.getRawAuthority();
    }
}
