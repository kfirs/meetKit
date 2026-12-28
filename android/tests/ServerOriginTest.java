package com.inpersonmeetkit.app;
public class ServerOriginTest {
    public static void main(String[] args)throws Exception {
        String[] accepted={"https://meet.example","https://meet.example:8443/","HTTPS://meet.example/"};
        String[] expected={"https://meet.example","https://meet.example:8443","https://meet.example"};
        for(int i=0;i<accepted.length;i++)if(!ServerOrigin.parse(accepted[i]).equals(expected[i]))throw new AssertionError(accepted[i]);
        String[] rejected={"http://meet.example","https://user:token@meet.example","https://meet.example/path","https://meet.example?q=true","https://meet.example/#fragment","file:///tmp","https://meet.example:0","https://meet.example:65536","https:///meet.example","javascript:alert(1)","https://meet.example:abc"};
        for(String s:rejected){boolean fail=false;try{ServerOrigin.parse(s);}catch(Exception e){fail=true;}if(!fail)throw new AssertionError("Accepted "+s);}
        System.out.println("14 endpoint origin checks passed");
    }
}
