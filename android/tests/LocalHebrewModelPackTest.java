package com.inpersonmeetkit.app;
import org.json.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.LocalTranscriptLab.*;

final class LocalHebrewModelPackTest {
 static int n;
 static void check(boolean b){n++;if(!b)throw new AssertionError("check "+n);}
 interface Work{void run()throws Exception;}
 static void denied(String expected,Work w)throws Exception{try{w.run();throw new AssertionError("accepted "+expected);}catch(IOException ex){if(!expected.equals(ex.getMessage()))throw new AssertionError("expected "+expected+" got "+ex.getMessage());n++;}}
 static String id(long n){return String.format(Locale.ROOT,"00000000-0000-0000-0000-%012d",n);}
 public static void main(String[] args)throws Exception{
  Path root=Files.createTempDirectory("modelpack-host");AtomicBoolean stop=new AtomicBoolean(false);
  try{
   Map<String,byte[]> source=new LinkedHashMap<>();int i=0;
   for(String name:new String[]{"encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"})source.put(name,new byte[]{(byte)++i,2,3});
   JSONArray pins=new JSONArray();for(Map.Entry<String,byte[]> e:source.entrySet())pins.put(new JSONObject().put("name",e.getKey()).put("bytes",e.getValue().length).put("sha256",hash(e.getValue())));
   JSONObject m=new JSONObject().put("files",pins);
   LocalHebrewModelPack.Pack p=LocalHebrewModelPack.Pack.hostFixture(root.toFile(),id(1),m);
   LocalHebrewModelPack.Pack other=LocalHebrewModelPack.Pack.hostFixture(root.toFile(),id(2),m);
   LocalHebrewModelPack.Owner owner=x->x.equals(id(1));
   LocalHebrewModelPack.Source input=name->new ByteArrayInputStream(source.get(name));
   check("absent".equals(p.inspect(owner,stop::get).getString("state")));
   denied("model_owner_required",()->other.inspect(owner,stop::get));
   denied("explicit_model_import_required",()->p.importPack("he",false,input,owner,stop::get));
   denied("language_unqualified",()->p.importPack("en",true,input,owner,stop::get));
   denied("model_asset_digest_mismatch",()->p.importPack("he",true,name->new ByteArrayInputStream(new byte[]{3,3,3}),owner,stop::get));
   check("absent".equals(p.inspect(owner,stop::get).getString("state")));
   denied("model_asset_size_mismatch",()->p.importPack("he",true,name->new ByteArrayInputStream(new byte[4]),owner,stop::get));
   AtomicBoolean cancel=new AtomicBoolean(false);
   denied("decode_canceled",()->p.importPack("he",true,name->{cancel.set(true);return input.open(name);},owner,cancel::get));
   check("absent".equals(p.inspect(owner,stop::get).getString("state")));
   JSONObject installed=p.importPack("he",true,input,owner,stop::get);
   check("verified".equals(installed.getString("state"))&&!installed.getBoolean("real_meeting_processing_available")&&installed.getBoolean("test_fixture"));
   check("present_unverified".equals(p.inspect(owner,stop::get).getString("state")));
   check("verified".equals(p.verifyInstalled(owner,stop::get).getString("state")));
   check("verified".equals(p.importPack("he",true,name->{throw new AssertionError("re-import opened source");},owner,stop::get).getString("state")));
   File model;
   try(LocalHebrewModelPack.Pack.VerifiedLease lease=p.lease(owner,stop::get)){
    model=lease.exactFile("tokens.txt");check(model.length()==3);
    denied("invalid_model_filename",()->lease.exactFile("../escape"));
    check("busy".equals(p.inspect(owner,stop::get).getString("state")));
    denied("model_pack_busy",()->p.remove(true,owner,stop::get));
   }
   Files.write(model.toPath(),new byte[]{9,9,9});
   denied("model_asset_digest_mismatch",()->p.verifyInstalled(owner,stop::get));
   check("invalid".equals(p.verifyStatus(owner,stop::get).getString("state")));
   denied("model_asset_digest_mismatch",()->p.importPack("he",true,input,owner,stop::get));
   denied("explicit_model_removal_required",()->p.remove(false,owner,stop::get));
   Files.write(model.toPath(),new byte[5]);check("invalid".equals(p.verifyStatus(owner,stop::get).getString("state")));
   check("absent".equals(p.remove(true,owner,stop::get).getString("state")));
   check("absent".equals(other.inspect(x->true,stop::get).getString("state")));
   // Simulate crash leaving bounded partial stage; explicit recovery only.
   Path stage=root.resolve("local-model-pack-v1").resolve(id(1)).resolve("stage");
   Files.createDirectory(stage);Files.write(stage.resolve("tokens.txt"),new byte[]{1});
   check("recovery_required".equals(p.inspect(owner,stop::get).getString("state")));
   denied("explicit_model_recovery_required",()->p.recover(false,owner,stop::get));
   check("absent".equals(p.recover(true,owner,stop::get).getString("state"))&&!Files.exists(stage));
   // Production exact pins reject tiny synthetic files; no real model bytes accessed.
   LocalHebrewModelPack.Pack actual=LocalHebrewModelPack.Pack.pinned(root.toFile(),id(3));
   denied("model_asset_size_mismatch",()->actual.importPack("he",true,input,x->true,stop::get));
   check("absent".equals(actual.inspect(x->true,stop::get).getString("state")));
   System.out.println("LocalHebrewModelPack: "+n+" checks; synthetic files and actual pin rejection only.");
  }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){paths.sorted(Comparator.reverseOrder()).forEach(x->{try{Files.deleteIfExists(x);}catch(IOException e){}});}}
 }
}
