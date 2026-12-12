package com.marketintelligence.app

import android.Manifest
import android.app.Activity
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.messaging.FirebaseMessaging
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import kotlin.concurrent.thread

private const val API_BASE = "https://chatgpt-trading-strategy-assistant-y6ki.onrender.com"

class MainActivity : Activity() {
    private val auth by lazy { FirebaseAuth.getInstance() }
    private lateinit var status: TextView
    private lateinit var email: EditText
    private lateinit var password: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        createNotificationChannel()
        requestNotificationPermission()

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(40, 48, 40, 32)
        }
        root.addView(TextView(this).apply {
            text = "Market Intelligence"
            textSize = 26f
        })
        root.addView(TextView(this).apply {
            text = "Sign in with your Firebase account to register this phone for private market alerts."
            textSize = 15f
        })
        email = EditText(this).apply { hint = "Email"; inputType = 33 }
        password = EditText(this).apply { hint = "Password"; inputType = 129 }
        status = TextView(this).apply { text = "Waiting for Firebase setup."; textSize = 14f }
        root.addView(email)
        root.addView(password)
        root.addView(Button(this).apply {
            text = "Create account"
            setOnClickListener { authenticate(create = true) }
        })
        root.addView(Button(this).apply {
            text = "Sign in"
            setOnClickListener { authenticate(create = false) }
        })
        root.addView(status)
        setContentView(root)

        auth.currentUser?.let { registerCurrentDevice() }
    }

    private fun authenticate(create: Boolean) {
        val e = email.text.toString().trim()
        val p = password.text.toString()
        if (e.isBlank() || p.length < 6) {
            status.text = "Enter a valid email and a password of at least 6 characters."
            return
        }
        status.text = "Authenticating…"
        val task = if (create) auth.createUserWithEmailAndPassword(e, p)
                   else auth.signInWithEmailAndPassword(e, p)
        task.addOnCompleteListener { result ->
            if (result.isSuccessful) registerCurrentDevice()
            else status.text = "Authentication failed. Check your details and Firebase Email/Password sign-in settings."
        }
    }

    private fun registerCurrentDevice() {
        val user = auth.currentUser ?: return
        status.text = "Getting secure device registration…"
        user.getIdToken(true).addOnSuccessListener { tokenResult ->
            FirebaseMessaging.getInstance().token.addOnSuccessListener { fcmToken ->
                val id = getSharedPreferences("device", Context.MODE_PRIVATE)
                    .getString("id", null) ?: UUID.randomUUID().toString().also {
                        getSharedPreferences("device", Context.MODE_PRIVATE).edit().putString("id", it).apply()
                    }
                thread {
                    val result = postDevice(tokenResult.token ?: return@thread, id, fcmToken)
                    runOnUiThread { status.text = result }
                }
            }.addOnFailureListener { status.text = "Could not obtain an FCM token. Check Google Play services." }
        }.addOnFailureListener { status.text = "Could not obtain Firebase sign-in token. Sign in again." }
    }

    private fun postDevice(idToken: String, deviceId: String, fcmToken: String): String {
        return try {
            val connection = (URL("$API_BASE/devices/register").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 15000
                readTimeout = 15000
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
                setRequestProperty("Authorization", "Bearer $idToken")
            }
            val body = """{"device_id":"$deviceId","platform":"android","fcm_token":"$fcmToken"}"""
            connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val response = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            connection.disconnect()
            if (code in 200..299) "This phone is registered for private notifications."
            else "Device registration not complete (HTTP $code). Check backend Firebase and encryption configuration."
        } catch (_: Exception) {
            "Could not reach the backend. Check your internet connection and try again."
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel("market_alerts", "Market alerts", NotificationManager.IMPORTANCE_HIGH)
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    private fun requestNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 2001)
        }
    }
}
