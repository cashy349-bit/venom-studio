"""Fixed Android shell. AI supplies offline HTML/CSS/JS assets only."""
import re, hashlib, json, io, zipfile
from store import make_zip, parse_project
ASSETS={'index.html','style.css','app.js'}
def project(name,assets):
    if not isinstance(assets,dict) or not assets.keys()<=ASSETS or not assets.get('index.html'): raise ValueError('Expected index.html and optional style.css/app.js only.')
    if any(not isinstance(x,str) or len(x.encode())>180_000 for x in assets.values()): raise ValueError('App assets too large.')
    label=re.sub(r'[^\w .-]','',name,flags=re.UNICODE).strip()[:45] or 'Venom App'
    appid='app.venom.generated.a'+hashlib.sha256(label.encode()).hexdigest()[:12]
    src={'settings.gradle':"pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }\ndependencyResolutionManagement { repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS); repositories { google(); mavenCentral() } }\nrootProject.name = 'GeneratedApp'\ninclude ':app'\n",
    'build.gradle':"plugins { id 'com.android.application' version '8.7.3' apply false }\n",
    'app/build.gradle':"plugins { id 'com.android.application' }\nandroid { namespace 'app.venom.shell'; compileSdk 35; defaultConfig { applicationId '"+appid+"'; minSdk 23; targetSdk 35; versionCode 1; versionName '1.0' } }\n",
    'app/src/main/AndroidManifest.xml':'<manifest xmlns:android="http://schemas.android.com/apk/res/android"><application android:label="'+label+'" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false" android:usesCleartextTraffic="false"><activity android:name="app.venom.shell.MainActivity" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity></application></manifest>',
    'app/src/main/java/app/venom/shell/MainActivity.java':'''package app.venom.shell;
import android.app.Activity;
import android.os.Bundle;
import android.webkit.*;
import android.net.Uri;
import java.io.*;
public class MainActivity extends Activity {
 @Override public void onCreate(Bundle state) {
  super.onCreate(state); WebView w=new WebView(this); setContentView(w);
  WebSettings s=w.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true);
  s.setAllowFileAccess(false); s.setAllowContentAccess(false); s.setBlockNetworkLoads(true); s.setJavaScriptCanOpenWindowsAutomatically(false);
  w.setWebViewClient(new WebViewClient(){
   @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r){return true;}
   @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r){
    Uri u=r.getUrl(); String p=u.getPath();
    if(!"https".equals(u.getScheme()) || !"appassets.androidplatform.net".equals(u.getHost()) || p==null) return blocked();
    String n=p.startsWith("/")?p.substring(1):p;
    String mime=n.equals("index.html")?"text/html":n.equals("style.css")?"text/css":n.equals("app.js")?"application/javascript":null;
    if(mime==null) return blocked();
    try { WebResourceResponse res=new WebResourceResponse(mime,"UTF-8",getAssets().open(n));
     java.util.Map<String,String> h=new java.util.HashMap<>(); h.put("Content-Security-Policy","default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; frame-src 'none'"); res.setResponseHeaders(h); return res;
    } catch(IOException e){return blocked();}
   }
   private WebResourceResponse blocked(){return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",java.util.Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));}
  });
  w.loadUrl("https://appassets.androidplatform.net/index.html");
 }
}''', 'README.md':'Offline WebView app. Build with JDK 17, Android SDK 35 and Gradle 8.9: gradle assembleDebug. Review assets before installing. No network permission or native bridges. Debug APK only.\n'}
    for p,v in assets.items(): src['app/src/main/assets/'+p]=v
    return src

def parse_assets(answer):
    f=parse_project(answer)
    if not f or not f.keys()<=ASSETS or 'index.html' not in f: raise ValueError('Model did not return a valid offline app. Expected FILE: index.html and optional style.css/app.js.')
    return f
