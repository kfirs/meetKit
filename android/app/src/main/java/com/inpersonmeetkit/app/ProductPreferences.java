package com.inpersonmeetkit.app;

import java.util.*;

/** App-private display preferences only. Names are not identities, connections or grants. */
final class ProductPreferences {
    static final int MAX_AGENTS=8,MAX_NAME=48;
    final List<String> names;
    final String selected,language;
    ProductPreferences(List<String> names,String selected,String language){
        if(names.size()>MAX_AGENTS||!validLanguage(language))throw new IllegalArgumentException("Invalid preferences");
        ArrayList<String> copy=new ArrayList<>();
        for(String name:names){if(!validName(name)||copy.contains(name))throw new IllegalArgumentException("Invalid name");copy.add(name);}
        if(!selected.isEmpty()&&!copy.contains(selected))throw new IllegalArgumentException("Unknown destination");
        this.names=Collections.unmodifiableList(copy);this.selected=selected;this.language=language;
    }
    static ProductPreferences empty(){return new ProductPreferences(Collections.emptyList(),"","manual");}
    static boolean validLanguage(String s){return "manual".equals(s)||"he".equals(s)||"en".equals(s)||"mixed".equals(s);}
    static boolean validName(String name){
        if(name==null||name.length()==0||name.length()>MAX_NAME||!name.equals(name.trim()))return false;
        boolean text=false;
        for(int i=0;i<name.length();){int cp=name.codePointAt(i);i+=Character.charCount(cp);
            if(Character.isLetterOrDigit(cp)){text=true;continue;}
            if(cp!=' '&&cp!='-'&&cp!='_')return false;
        }
        return text;
    }
    ProductPreferences add(String name){
        ArrayList<String> next=new ArrayList<>(names);next.add(name.trim());return new ProductPreferences(next,selected,language);
    }
    ProductPreferences remove(String name){
        ArrayList<String> next=new ArrayList<>(names);next.remove(name);return new ProductPreferences(next,selected.equals(name)?"":selected,language);
    }
    ProductPreferences choose(String name,String language){return new ProductPreferences(names,name,language);}
    String encode(){return language+"\n"+selected+"\n"+String.join("\n",names);}
    static ProductPreferences decode(String encoded){
        if(encoded==null||encoded.isEmpty())return empty();
        try{if(encoded.length()>MAX_AGENTS*(MAX_NAME+1)+MAX_NAME+32)return empty();
            String[] fields=encoded.split("\n",-1);if(fields.length<3)return empty();
            List<String> names=fields.length==3&&fields[2].isEmpty()?Collections.emptyList():Arrays.asList(fields).subList(2,fields.length);
            return new ProductPreferences(names,fields[1],fields[0]);
        }catch(RuntimeException invalid){return empty();}
    }
    static String languageLabel(String value){
        if("he".equals(value))return "Hebrew";
        if("en".equals(value))return "English";
        if("mixed".equals(value))return "Mixed Hebrew / English";
        return "Choose manually";
    }
    static String languageAvailability(String value){
        if("he".equals(value))return "Hebrew offline model requires device and app qualification.";
        if("en".equals(value)||"mixed".equals(value))return "Offline model for this language is not qualified.";
        return "Choose language when processing becomes available.";
    }
    static String agentEligibility(String delivery){
        if("local".equals(delivery)||delivery!=null&&delivery.startsWith("local ("))return "Send to agent unavailable · this meeting is local only; no verified connection.";
        return "Send to agent unavailable · no verified agent handoff or returned result.";
    }
}
