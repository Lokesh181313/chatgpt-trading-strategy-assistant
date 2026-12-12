package com.marketintelligence.app

import android.app.Notification
import android.app.NotificationManager
import android.content.Context
import android.os.Build
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

class MarketMessagingService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        val user = FirebaseAuth.getInstance().currentUser ?: return
        val base = BuildConfig.API_BASE_URL.trim().trimEnd('/')
        if (base.isBlank()) return
        user.getIdToken(true).addOnSuccessListener { result ->
            val deviceId = getSharedPreferences("device", Context.MODE_PRIVATE).getString("id", null) ?: return@addOnSuccessListener
            thread {
                try {
                    val connection = (URL("$base/devices/register").openConnection() as HttpURLConnection).apply {
                        requestMethod = "POST"; connectTimeout = 15000; readTimeout = 15000; doOutput = true
                        setRequestProperty("Content-Type", "application/json")
                        setRequestProperty("Authorization", "Bearer ${result.token}")
                    }
                    val body = JSONObject().put("device_id", deviceId).put("platform", "android")
                        .put("fcm_token", token).toString()
                    connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                    connection.responseCode
                    connection.disconnect()
                } catch (_: Exception) { /* Retry on next token refresh or sign-in. */ }
            }
        }
    }

    override fun onMessageReceived(message: RemoteMessage) {
        val title = message.notification?.title ?: "Market alert"
        val body = message.notification?.body ?: "A new alert requires your review."
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) Notification.Builder(this, "market_alerts")
                      else Notification.Builder(this)
        val notification = builder.setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(title).setContentText(body)
            .setStyle(Notification.BigTextStyle().bigText(body)).setAutoCancel(true).build()
        getSystemService(NotificationManager::class.java)
            .notify((System.currentTimeMillis() % Int.MAX_VALUE).toInt(), notification)
    }
}
