package kr.visitrace.app;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import androidx.core.content.ContextCompat;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

/** 화면이 꺼지거나 다른 앱으로 옮겨도 녹음이 이어지게 녹음하는 동안 알림이 있는 서비스를 켠다. */
@CapacitorPlugin(
    name = "RecordingService",
    permissions = @Permission(alias = "notifications", strings = { Manifest.permission.POST_NOTIFICATIONS })
)
public class RecordingServicePlugin extends Plugin {

    @PluginMethod
    public void start(PluginCall call) {
        if (Build.VERSION.SDK_INT >= 33 && getPermissionState("notifications") == PermissionState.PROMPT) {
            requestPermissionForAlias("notifications", call, "begin");
        } else {
            begin(call);
        }
    }

    /** 알림을 거절해도 녹음은 할 수 있다. */
    @PermissionCallback
    private void begin(PluginCall call) {
        try {
            Context context = getContext();
            ContextCompat.startForegroundService(context, new Intent(context, RecordingForegroundService.class));
            call.resolve();
        } catch (RuntimeException e) {
            call.reject("녹음 유지 서비스를 켜지 못했습니다.");
        }
    }

    @PluginMethod
    public void stop(PluginCall call) {
        getContext().stopService(new Intent(getContext(), RecordingForegroundService.class));
        call.resolve();
    }

    @Override
    protected void handleOnDestroy() {
        getContext().stopService(new Intent(getContext(), RecordingForegroundService.class));
    }
}
