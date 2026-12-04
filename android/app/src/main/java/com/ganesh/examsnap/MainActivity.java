package com.ganesh.examsnap; 
import android.os.Bundle; 
import com.getcapacitor.BridgeActivity; 
public class MainActivity extends BridgeActivity { 
@Override public void onCreate(Bundle s){ registerPlugin(ExamSnapDownloadsPlugin.class); super.onCreate(s); } 
}
