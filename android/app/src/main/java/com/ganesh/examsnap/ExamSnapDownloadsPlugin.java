package com.ganesh.examsnap;
import android.content.*;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.provider.Settings;
import android.util.Base64;
import android.webkit.MimeTypeMap;
import androidx.core.content.FileProvider;
import com.getcapacitor.*;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;

@CapacitorPlugin(name="ExamSnapDownloads")
public class ExamSnapDownloadsPlugin extends Plugin {
  private static final String SUBFOLDER="ExamSnap";

  @PluginMethod public void getAppVersion(PluginCall call) {
    try {
      PackageInfo pInfo=getContext().getPackageManager().getPackageInfo(getContext().getPackageName(),0);
      long code=(Build.VERSION.SDK_INT>=Build.VERSION_CODES.P)?pInfo.getLongVersionCode():pInfo.versionCode;
      JSObject out=new JSObject();
      out.put("versionCode",code);
      out.put("versionName",pInfo.versionName!=null?pInfo.versionName:"1.0");
      call.resolve(out);
    } catch(Exception e) { call.reject(e.getMessage(),e); }
  }

  @PluginMethod public void installApk(PluginCall call) {
    String apkUrl=call.getString("url","");
    if(apkUrl==null||apkUrl.trim().isEmpty()) { call.reject("Missing APK URL"); return; }
    if(Build.VERSION.SDK_INT>=Build.VERSION_CODES.O && !getContext().getPackageManager().canRequestPackageInstalls()) {
      Intent permIntent=new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+getContext().getPackageName()));
      permIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
      getContext().startActivity(permIntent);
      call.reject("PERMISSION_REQUIRED");
      return;
    }
    final String targetUrl=apkUrl.trim();
    new Thread(() -> {
      try {
        HttpURLConnection conn=(HttpURLConnection)new URL(targetUrl).openConnection();
        conn.setInstanceFollowRedirects(true);
        conn.setConnectTimeout(20000);
        conn.setReadTimeout(60000);
        if(conn.getResponseCode()>=400) throw new IOException("HTTP "+conn.getResponseCode());
        File outFile=new File(getContext().getCacheDir(),"examsnap_update.apk");
        try(InputStream in=conn.getInputStream(); FileOutputStream fos=new FileOutputStream(outFile)) {
          byte[] buf=new byte[8192]; int len;
          while((len=in.read(buf))!=-1) fos.write(buf,0,len);
        }
        Uri apkUri=FileProvider.getUriForFile(getContext(),getContext().getPackageName()+".fileprovider",outFile);
        Intent intent=new Intent(Intent.ACTION_VIEW);
        intent.setDataAndType(apkUri,"application/vnd.android.package-archive");
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_GRANT_READ_URI_PERMISSION);
        getContext().startActivity(intent);
        JSObject res=new JSObject(); res.put("started",true);
        call.resolve(res);
      } catch(Exception e) { call.reject(e.getMessage(),e); }
    }).start();
  }

  @PluginMethod public void save(PluginCall call) { saveFile(call); }
  @PluginMethod public void saveFile(PluginCall call) {
    try {
      String rawName=call.getString("fileName"); if(rawName==null||rawName.trim().isEmpty()) rawName=call.getString("filename","file.bin");
      if(rawName==null||rawName.trim().isEmpty()) rawName="file.bin";
      String fn=rawName.trim().replaceAll("[^a-zA-Z0-9._-]","_");
      String b64=call.getString("data","");
      if(b64==null) b64="";
      b64=b64.trim();
      int idx=b64.indexOf(",");
      if(b64.startsWith("data:")&&idx!=-1) b64=b64.substring(idx+1).trim();
      byte[] bytes=Base64.decode(b64,Base64.DEFAULT);
      String rel=Environment.DIRECTORY_DOWNLOADS+File.separator+SUBFOLDER;
      String mime=call.getString("mimeType","");
      if(mime==null||mime.trim().isEmpty()) mime=guessMime(fn); else mime=mime.trim();
      JSObject out=new JSObject();
      out.put("saved",true); out.put("fileName",fn); out.put("relativePath",rel+File.separator+fn);
      if(Build.VERSION.SDK_INT>=Build.VERSION_CODES.Q) {
        ContentResolver r=getContext().getContentResolver();
        ContentValues v=new ContentValues();
        v.put(MediaStore.MediaColumns.DISPLAY_NAME,fn);
        v.put(MediaStore.MediaColumns.MIME_TYPE,mime);
        v.put(MediaStore.MediaColumns.RELATIVE_PATH,rel);
        v.put(MediaStore.MediaColumns.IS_PENDING,1);
        Uri uri=r.insert(MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY),v);
        if(uri==null) throw new IOException("MediaStore insert failed");
        try(OutputStream os=r.openOutputStream(uri)) { if(os==null) throw new IOException("Null stream"); os.write(bytes); }
        ContentValues done=new ContentValues();
        done.put(MediaStore.MediaColumns.IS_PENDING,0);
        r.update(uri,done,null,null);
        out.put("uri",uri.toString());
      } else {
        File dir=new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS),SUBFOLDER);
        if(!dir.exists()&&!dir.mkdirs()) throw new IOException("mkdir failed");
        File f=new File(dir,fn);
        try(FileOutputStream fos=new FileOutputStream(f)) { fos.write(bytes); }
        out.put("uri",Uri.fromFile(f).toString());
      }
      call.resolve(out);
    } catch(Exception e) { call.reject(e.getMessage(),e); }
  }

  private String guessMime(String name) {
    int d=name.lastIndexOf('.');
    if(d<0||d==name.length()-1) return "application/octet-stream";
    String ext=name.substring(d+1).toLowerCase();
    if("pdf".equals(ext)) return "application/pdf";
    if("jpg".equals(ext)||"jpeg".equals(ext)) return "image/jpeg";
    if("png".equals(ext)) return "image/png";
    if("xlsx".equals(ext)) return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
    if("docx".equals(ext)) return "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
    String g=MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
    return g!=null?g:"application/octet-stream";
  }
}
