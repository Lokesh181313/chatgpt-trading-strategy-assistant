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

    private fun addText(parent: LinearLayout, value: String, size: Float = 14f) {
        parent.addView(TextView(this).apply {
            text = value
            textSize = size
            setPadding(0, 8, 0, 8)
        })
    }

    private fun showLogin() {
        root = newRoot()
        addText(root, "Market Intelligence", 26f)
        addText(root, "Sign in with your Firebase account to register this phone for private market alerts.", 15f)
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
        addText(root, "Market Intelligence", 26f)
        addText(root, "Private device alerts are enabled for this phone.", 15f)
        addText(root, message)
        status = TextView(this).apply {
            text = "Choose a section to load the latest saved scan records and technical alerts."
            textSize = 14f
        }
        root.addView(status)
        root.addView(Button(this).apply {
            text = "Live market dashboard"
            setOnClickListener { loadLiveMarketDashboard() }
        })
        root.addView(Button(this).apply {
            text = "Futures & options chain"
            setOnClickListener { loadFyersOptionChain() }
        })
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
            text = "FYERS stream status"
            setOnClickListener { loadStreamStatus() }
        })
        root.addView(Button(this).apply {
            text = "Start FYERS read-only stream"
            setOnClickListener {
                android.app.AlertDialog.Builder(this@MainActivity)
                    .setTitle("Start FYERS market-data stream?")
                    .setMessage("This connects read-only market data for NSE:RELIANCE-EQ. It does not place orders.")
                    .setNegativeButton("Cancel", null)
                    .setPositiveButton("Start") { _, _ -> startFyersStream() }
                    .show()
            }
        })
        root.addView(Button(this).apply {
            text = "Stop FYERS stream"
            setOnClickListener { stopFyersStream() }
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

    private fun loadLiveMarketDashboard() {
        status.text = "Loading FYERS market quotes…"
        thread {
            val symbols = listOf(
                "NSE:NIFTY50-INDEX",
                "NSE:NIFTYBANK-INDEX",
                "NSE:RELIANCE-EQ",
                "NSE:HDFCBANK-EQ",
                "NSE:SBIN-EQ",
                "NSE:TCS-EQ",
                "NSE:INFY-EQ"
            )
            val result = try {
                val connection = (URL("$backendBase/market-data/fyers/ltp").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 15000
                    readTimeout = 20000
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json")
                }
                val body = JSONObject()
                    .put("symbols", org.json.JSONArray(symbols))
                    .put("segment", "CASH").toString()
                connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                val code = connection.responseCode
                val response = (if (code in 200..299) connection.inputStream else connection.errorStream)
                    ?.bufferedReader()?.use { it.readText() } ?: ""
                if (code in 200..299) Pair(true, response) else Pair(false, "HTTP $code")
            } catch (_: Exception) {
                Pair(false, "Could not reach FYERS market-data API.")
            }
            runOnUiThread {
                status.text = if (result.first) formatLiveMarketDashboard(result.second)
                    else "Live market dashboard unavailable: ${result.second}"
            }
        }
    }

    private fun formatLiveMarketDashboard(body: String): String {
        return try {
            val json = JSONObject(body)
            val normalized = json.optJSONObject("normalized")
            val quotes = normalized?.optJSONArray("quotes")
            val output = StringBuilder()
            output.append("FYERS MARKET DASHBOARD\n")
            output.append("Quote snapshot received: ${json.optString("received_at", "N/A")}\n")
            output.append("Freshness: ${normalized?.optString("freshness", "UNKNOWN")}\n")
            output.append("Note: Quote API does not provide a verified last-trade timestamp.\n\n")
            if (quotes == null || quotes.length() == 0) {
                output.append("No quote rows returned. Check symbol availability and FYERS permissions.")
            } else {
                for (i in 0 until quotes.length()) {
                    val item = quotes.optJSONObject(i) ?: continue
                    output.append("${item.optString("symbol", "Unknown")}\n")
                    output.append("LTP: ${item.opt("last_price") ?: "N/A"}")
                    output.append(" | Change: ${item.opt("change_percent") ?: "N/A"}%\n")
                    output.append("Open: ${item.opt("open") ?: "N/A"}")
                    output.append("  High: ${item.opt("high") ?: "N/A"}")
                    output.append("  Low: ${item.opt("low") ?: "N/A"}\n")
                    output.append("Volume: ${item.opt("volume") ?: "N/A"}\n\n")
                }
            }
            output.toString()
        } catch (_: Exception) {
            "Could not read FYERS quote response. Please retry."
        }
    }

    private fun loadFyersOptionChain() {
        status.text = "Loading FYERS NIFTY option chain…"
        thread {
            val result = try {
                val connection = (URL("$backendBase/market-data/fyers/option-chain").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 15000
                    readTimeout = 25000
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json")
                }
                val body = JSONObject()
                    .put("symbol", "NSE:NIFTY50-INDEX")
                    .put("strikecount", 5)
                    .put("greeks", true)
                    .toString()
                connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                val code = connection.responseCode
                val response = (if (code in 200..299) connection.inputStream else connection.errorStream)
                    ?.bufferedReader()?.use { it.readText() } ?: ""
                if (code in 200..299) Pair(true, response) else Pair(false, "HTTP $code")
            } catch (_: Exception) {
                Pair(false, "Could not reach FYERS option-chain API.")
            }
            runOnUiThread {
                status.text = if (result.first) formatFyersOptionChain(result.second)
                    else "Futures & options chain unavailable: ${result.second}"
            }
        }
    }

    private fun formatFyersOptionChain(body: String): String {
        return try {
            val envelope = JSONObject(body)
            val data = envelope.optJSONObject("payload")?.optJSONObject("data")
            val chain = data?.optJSONArray("optionsChain")
            val expiries = data?.optJSONArray("expiryData")
            val out = StringBuilder()
            out.append("NIFTY OPTIONS CHAIN\\n")
            out.append("Snapshot received: ${envelope.optString("received_at", "N/A")}\\n")
            out.append("Freshness: ${envelope.optString("freshness", "UNKNOWN")}\\n")
            out.append("Call OI: ${data?.opt("callOi") ?: "N/A"} | Put OI: ${data?.opt("putOi") ?: "N/A"}\\n")
            if (expiries != null && expiries.length() > 0) {
                out.append("Available expiries: ")
                for (i in 0 until expiries.length()) {
                    val expiry = expiries.optJSONObject(i) ?: continue
                    if (i > 0) out.append(", ")
                    out.append("${expiry.optString("date")} [${expiry.optString("expiry")}]")
                }
                out.append("\\n")
            }
            out.append("Strike | Type | LTP | OI | OI change | IV | Delta | Theta\\n")
            if (chain == null || chain.length() == 0) {
                out.append("No option contracts returned. Check FYERS F&O data permissions.")
            } else {
                for (i in 0 until chain.length()) {
                    val item = chain.optJSONObject(i) ?: continue
                    if (item.optInt("strike_price", -1) < 0) continue
                    val greeks = item.optJSONObject("greeks")
                    out.append("${item.opt("strike_price")} | ${item.optString("option_type")} | ")
                    out.append("${item.opt("ltp") ?: "N/A"} | ${item.opt("oi") ?: "N/A"} | ")
                    out.append("${item.opt("oich") ?: "N/A"} | ${greeks?.opt("iv") ?: "N/A"} | ")
                    out.append("${greeks?.opt("delta") ?: "N/A"} | ${greeks?.opt("theta") ?: "N/A"}\\n")
                }
            }
            out.append("\\nRead-only snapshot. No orders are placed.")
            out.toString()
        } catch (_: Exception) {
            "Could not read FYERS option-chain response. Please retry."
        }
    }

    private fun loadStreamStatus() {
        status.text = "Checking stream status…"
        thread {
            val result = try {
                val connection = (URL("$backendBase/market-data/stream/status").openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"; connectTimeout = 15000; readTimeout = 15000
                }
                val code = connection.responseCode
                val body = (if (code in 200..299) connection.inputStream else connection.errorStream)
                    ?.bufferedReader()?.use { it.readText() } ?: ""
                if (code in 200..299) Pair(true, body) else Pair(false, "HTTP $code")
            } catch (_: Exception) {
                Pair(false, "Could not reach the backend.")
            }
            runOnUiThread {
                status.text = if (result.first) {
                    try {
                        val json = JSONObject(result.second)
                        val providers = json.optJSONObject("providers")
                        val fyers = providers?.optJSONObject("fyers")
                        val store = json.optJSONObject("store")
                        "FYERS: ${fyers?.optString("status", "UNKNOWN")}\n" +
                            "Socket connected: ${store?.optBoolean("connected", false)}\n" +
                            "First tick received: ${store?.optBoolean("first_tick_received", false)}\n" +
                            "Symbols seen: ${store?.optInt("symbols_seen", 0)}"
                    } catch (_: Exception) { "Could not read stream status." }
                } else "Stream status unavailable: ${result.second}"
            }
        }
    }

    private fun startFyersStream() {
        sendFyersStreamCommand(start = true)
    }

    private fun stopFyersStream() {
        sendFyersStreamCommand(start = false)
    }

    private fun sendFyersStreamCommand(start: Boolean) {
        val user = auth.currentUser
        if (user == null) {
            status.text = "Please sign in again before controlling the FYERS stream."
            return
        }
        status.text = if (start) "Requesting FYERS read-only connection…" else "Requesting FYERS stream stop…"
        user.getIdToken(false).addOnSuccessListener { tokenResult ->
            val token = tokenResult.token
            if (token.isNullOrBlank()) {
                status.text = "Could not obtain a secure Firebase session. Please sign in again."
                return@addOnSuccessListener
            }
            thread {
                val result = try {
                    val endpoint = if (start) "/market-data/stream/fyers/start" else "/market-data/stream/fyers/stop"
                    val connection = (URL("$backendBase$endpoint").openConnection() as HttpURLConnection).apply {
                        requestMethod = "POST"; connectTimeout = 15000; readTimeout = 20000
                        setRequestProperty("Authorization", "Bearer $token")
                        if (start) {
                            doOutput = true
                            setRequestProperty("Content-Type", "application/json")
                        }
                    }
                    if (start) {
                        val body = JSONObject()
                            .put("symbols", org.json.JSONArray().put("NSE:RELIANCE-EQ"))
                            .put("mode", "SymbolUpdate").toString()
                        connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                    }
                    val code = connection.responseCode
                    val response = (if (code in 200..299) connection.inputStream else connection.errorStream)
                        ?.bufferedReader()?.use { it.readText() } ?: ""
                    if (code in 200..299) Pair(true, response) else Pair(false, "HTTP $code")
                } catch (_: Exception) {
                    Pair(false, "Could not reach the backend.")
                }
                runOnUiThread {
                    status.text = if (result.first) {
                        if (start) "Start request accepted. This does not prove live ticks. Check FYERS stream status."
                        else "FYERS stream stop request completed."
                    } else "FYERS stream command failed: ${result.second}"
                }
            }
        }.addOnFailureListener {
            status.text = "Firebase session unavailable. Please sign in again."
        }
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
                if (code in 200..299) Pair(true, body) else Pair(false, "HTTP $code")
            } catch (e: Exception) {
                Pair(false, "Could not load data: ${e.javaClass.simpleName}")
            }
            runOnUiThread {
                status.text = if (result.first) formatSummary(title, result.second)
                    else "$title unavailable\n${result.second}"
            }
        }
    }

    private fun formatSummary(title: String, body: String): String {
        return try {
            val json = JSONObject(body)
            val output = StringBuilder()
            if (title == "Scanner history") {
                val records = json.optJSONArray("records")
                val count = records?.length() ?: 0
                output.append("SCANNER HISTORY\nSaved records: $count\n\n")
                if (count == 0) {
                    output.append("No scan records yet. Run a rotating universe scan from the backend before checking this section again.")
                } else {
                    for (i in 0 until count) {
                        val item = records!!.optJSONObject(i) ?: continue
                        output.append("${item.optString("symbol", "Unknown")}  •  ${item.optString("action", "N/A")}\n")
                        output.append("Provider: ${item.optString("provider", "N/A")}  |  Score: ${item.opt("confluence_score") ?: "N/A"}\n")
                        output.append("Close: ${item.opt("close") ?: "N/A"}\n")
                        output.append("Scanned: ${item.optString("scanned_at", "N/A")}\n\n")
                    }
                }
            } else {
                val alerts = json.optJSONArray("alerts")
                val count = alerts?.length() ?: 0
                output.append("TECHNICAL SCAN ALERTS\nSaved alerts: $count\n\n")
                if (count == 0) {
                    output.append("No technical alerts yet. Alerts are created only when a historical scan produces a qualifying BUY_WATCH or SELL_WATCH result.")
                } else {
                    for (i in 0 until count) {
                        val item = alerts!!.optJSONObject(i) ?: continue
                        output.append("${item.optString("symbol", "Unknown")}  •  ${item.optString("signal", "N/A")}\n")
                        output.append("Severity: ${item.optString("severity", "N/A")}  |  Score: ${item.opt("score") ?: "N/A"}\n")
                        output.append("Provider: ${item.optString("provider", "N/A")}  |  Status: ${item.optString("status", "REVIEW_REQUIRED")}\n")
                        output.append("As of: ${item.optString("as_of", "N/A")}\n\n")
                    }
                }
                output.append("\nNote: Historical screening alerts require manual review; they are not live trade instructions.")
            }
            output.toString()
        } catch (_: Exception) {
            "Could not read the server response. Please refresh and try again."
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
