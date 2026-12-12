package com.marketintelligence.app

import android.Manifest
import android.app.Activity
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.messaging.FirebaseMessaging
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import kotlin.concurrent.thread

class MainActivity : Activity() {
    private val auth by lazy { FirebaseAuth.getInstance() }
    private lateinit var root: LinearLayout
    private lateinit var status: TextView
    private lateinit var email: EditText
    private lateinit var password: EditText
    private var backendBase = ""

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        createNotificationChannel()
        requestNotificationPermission()
        backendBase = BuildConfig.API_BASE_URL.trim().trimEnd('/')
        showLogin()
        auth.currentUser?.let { registerCurrentDevice() }
    }

    private fun newRoot() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(40, 48, 40, 32)
    }

    private fun showLogin() {
        root = newRoot()
        root.addView(TextView(this).apply { text = "Market Intelligence"; textSize = 26f })
        root.addView(TextView(this).apply {
            text = "Sign in with your Firebase account to register this phone for private market alerts."
            textSize = 15f
        })
        email = EditText(this).apply { hint = "Email"; inputType = 33 }
        password = EditText(this).apply { hint = "Password"; inputType = 129 }
        status = TextView(this).apply { text = "Sign in to continue."; textSize = 14f }
        root.addView(email); root.addView(password)
        root.addView(Button(this).apply { text = "Create account"; setOnClickListener { authenticate(true) } })
        root.addView(Button(this).apply { text = "Sign in"; setOnClickListener { authenticate(false) } })
        root.addView(status)
        setContentView(root)
    }

    private fun authenticate(create: Boolean) {
        val e = email.text.toString().trim()
        val p = password.text.toString()
        if (e.isBlank() || p.length < 6) {
            status.text = "Enter a valid email and a password of at least 6 characters."
            return
        }
        status.text = "Authenticating…"
        val task = if (create) auth.createUserWithEmailAndPassword(e, p) else auth.signInWithEmailAndPassword(e, p)
        task.addOnCompleteListener { result ->
            if (result.isSuccessful) registerCurrentDevice()
            else status.text = "Authentication failed. Check your details and Firebase Email/Password sign-in settings."
        }
    }

    private fun registerCurrentDevice() {
        if (backendBase.isBlank()) {
            status.text = "Firebase sign-in succeeded, but the app build has no backend URL."
            return
        }
        val user = auth.currentUser ?: return
        status.text = "Registering this phone securely…"
        user.getIdToken(true).addOnSuccessListener { tokenResult ->
            FirebaseMessaging.getInstance().token.addOnSuccessListener { fcmToken ->
                val prefs = getSharedPreferences("device", Context.MODE_PRIVATE)
                val id = prefs.getString("id", null) ?: UUID.randomUUID().toString().also {
                    prefs.edit().putString("id", it).apply()
                }
                thread {
                    val result = postDevice(backendBase, tokenResult.token ?: return@thread, id, fcmToken)
                    runOnUiThread {
                        if (result.first) showDashboard(result.second)
                        else status.text = result.second
                    }
                }
            }.addOnFailureListener { status.text = "Could not obtain an FCM token. Check Google Play services." }
        }.addOnFailureListener { status.text = "Could not obtain Firebase sign-in token. Sign in again." }
    }

    private fun postDevice(base: String, idToken: String, deviceId: String, fcmToken: String): Pair<Boolean, String> {
        return try {
            val connection = (URL("$base/devices/register").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"; connectTimeout = 15000; readTimeout = 15000; doOutput = true
                setRequestProperty("Content-Type", "application/json")
                setRequestProperty("Authorization", "Bearer $idToken")
            }
            val body = JSONObject().put("device_id", deviceId).put("platform", "android")
                .put("fcm_token", fcmToken).toString()
            connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            val code = connection.responseCode
            if (code in 200..299) Pair(true, "This phone is registered for private notifications.")
            else Pair(false, "Device registration failed (HTTP $code). Please retry.")
        } catch (_: Exception) { Pair(false, "Could not reach the backend. Check internet connection and try again.") }
    }

    private fun showDashboard(message: String) {
        root = newRoot()
        root.addView(TextView(this).apply { text = "Market Intelligence"; textSize = 26f })
        root.addView(TextView(this).apply {
            text = "Private device alerts are enabled for this phone."
            textSize = 15f
        })
        root.addView(TextView(this).apply {
            text = message
            textSize = 14f
        })
        status = TextView(this).apply {
            text = "Choose a section to load the latest saved scan records and technical alerts."
            textSize = 14f
        }
        root.addView(status)
        root.addView(Button(this).apply {
            text = "Market scanner history"
            setOnClickListener { loadBackendSection("/scanner/history?limit=50", "Scanner history") }
        })
        root.addView(Button(this).apply {
            text = "Technical scan alerts"
            setOnClickListener { loadBackendSection("/scanner/alerts?limit=50", "Technical scan alerts") }
        })
        root.addView(Button(this).apply {
            text = "Refresh device registration"
            setOnClickListener { registerCurrentDevice() }
        })
        root.addView(Button(this).apply {
            text = "Sign out"
            setOnClickListener {
                auth.signOut()
                showLogin()
            }
        })
        setContentView(root)
    }

    private fun loadBackendSection(path: String, title: String) {
        status.text = "Loading $title…"
        thread {
            val result = try {
                val connection = (URL("$backendBase$path").openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"; connectTimeout = 15000; readTimeout = 15000
                }
                val code = connection.responseCode
                val stream = if (code in 200..299) connection.inputStream else connection.errorStream
                val body = stream?.bufferedReader()?.use { it.readText() } ?: ""
                if (code in 200..299) Pair(true, body) else Pair(false, "HTTP $code: $body")
            } catch (e: Exception) {
                Pair(false, "Could not load data: ${e.javaClass.simpleName}")
            }
            runOnUiThread {
                status.text = if (result.first) "$title\n\n${formatSummary(title, result.second)}"
                    else "$title unavailable\n${result.second}"
            }
        }
    }

    private fun formatSummary(title: String, body: String): String {
        return try {
            val json = JSONObject(body)
            if (title == "Scanner history") {
                val records = json.optJSONArray("records")
                "Saved scan records: ${records?.length() ?: 0}\n\n" + body.take(5000)
            } else {
                val alerts = json.optJSONArray("alerts")
                "Saved technical alerts: ${alerts?.length() ?: 0}\n\n" + body.take(5000)
            }
        } catch (_: Exception) { body.take(5000) }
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
