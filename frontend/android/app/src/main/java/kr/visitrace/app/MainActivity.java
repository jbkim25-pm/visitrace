package kr.visitrace.app;

import android.os.Bundle;
import android.view.WindowManager;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        registerPlugin(RecordingServicePlugin.class);
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        // 환자 정보가 화면 캡처와 최근 앱 미리보기에 남지 않게 한다.
        getWindow().setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE);
    }
}
