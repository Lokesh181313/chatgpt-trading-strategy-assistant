package com.marketintelligence.app

import android.Manifest
import android.app.Activity
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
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
    private val optionTickHandler = Handler(Looper.getMainLooper())
    private var optionPollingRunnable: Runnable? = null
    private var optionPollInFlight = false
    private val optionPriceViews = mutableMapOf<String, TextView>()
    private val optionSnapshotPrices = mutableMapOf<String, String>()
    private var optionFeedStatusView: TextView? = null
    private var optionPollDiagnosticView: TextView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        createNotificationChannel()
        requestNotificationPermission()
        backendBase = BuildConfig.API_BASE_URL.trim().trimEnd('/')
        showLogin()
        auth.currentUser?.let { registerCurrentDevice() }
    }

    private var currentScreen = "login"

    private fun newRoot() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(20, 18, 20, 24)
        setBackgroundColor(android.graphics.Color.rgb(246, 248, 251))
    }

    private fun setScrollableContent(content: LinearLayout) {
        setContentView(android.widget.ScrollView(this).apply {
            isFillViewport = true
            addView(content)
        })
    }

    private fun addText(parent: LinearLayout, value: String, size: Float = 14f) {
        parent.addView(TextView(this).apply {
            text = value
            textSize = size
            setTextColor(android.graphics.Color.rgb(35, 45, 60))
            setPadding(0, 8, 0, 8)
        })
    }

    private fun addActionCard(parent: LinearLayout, title: String, subtitle: String, action: () -> Unit) {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(18, 16, 18, 16)
            background = android.graphics.drawable.GradientDrawable().apply {
                setColor(android.graphics.Color.WHITE)
                cornerRadius = 18f
                setStroke(1, android.graphics.Color.rgb(225, 231, 239))
            }
            isClickable = true
            isFocusable = true
            elevation = 2f
            setOnClickListener { action() }
        }
        card.addView(TextView(this).apply {
            text = title
            textSize = 17f
            setTextColor(android.graphics.Color.rgb(25, 42, 65))
            setTypeface(null, android.graphics.Typeface.BOLD)
        })
        card.addView(TextView(this).apply {
            text = subtitle
            textSize = 13f
            setTextColor(android.graphics.Color.rgb(100, 112, 128))
            setPadding(0, 5, 0, 0)
        })
        parent.addView(card, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = 12 })
    }

    private fun showDetailScreen(title: String, loadingMessage: String = "Loading…") {
        stopOptionTickPolling()
        currentScreen = "detail"
        root = newRoot()
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(android.graphics.Color.rgb(246, 248, 251))
        }
        val toolbar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = android.view.Gravity.CENTER_VERTICAL
            setPadding(12, 8, 12, 8)
            setBackgroundColor(android.graphics.Color.WHITE)
            elevation = 6f
        }
        toolbar.addView(Button(this).apply {
            text = "‹  BACK"
            isAllCaps = false
            setOnClickListener { showDashboard("Dashboard") }
        })
        toolbar.addView(TextView(this).apply {
            text = title
            textSize = 19f
            setTypeface(null, android.graphics.Typeface.BOLD)
            setTextColor(android.graphics.Color.rgb(25, 42, 65))
            setPadding(12, 8, 0, 8)
        })
        page.addView(toolbar, LinearLayout.LayoutParams(-1, -2))
        status = TextView(this).apply {
            text = loadingMessage
            textSize = 15f
            setTextColor(android.graphics.Color.rgb(55, 68, 84))
            setPadding(16, 18, 16, 18)
            background = android.graphics.drawable.GradientDrawable().apply {
                setColor(android.graphics.Color.WHITE)
                cornerRadius = 16f
                setStroke(1, android.graphics.Color.rgb(225, 231, 239))
            }
        }
        root.addView(status, LinearLayout.LayoutParams(-1, -2))
        page.addView(android.widget.ScrollView(this).apply {
            isFillViewport = true
            addView(root)
        }, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(page)
    }

    @Suppress("DEPRECATION")
    override fun onBackPressed() {
        if (currentScreen == "detail" && auth.currentUser != null) showDashboard("Dashboard")
        else if (currentScreen == "dashboard") {
            android.app.AlertDialog.Builder(this)
                .setTitle("Exit Market Intelligence?")
                .setMessage("You can return to the app by opening it again.")
                .setNegativeButton("Stay", null)
                .setPositiveButton("Exit") { _, _ -> finish() }.show()
        } else super.onBackPressed()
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
        currentScreen = "dashboard"
        root = newRoot()
        addText(root, "MARKET INTELLIGENCE", 25f)
        addText(root, "Your read-only market workspace", 14f)
        val notice = TextView(this).apply {
            text = "PRIVATE DEVICE ALERTS ENABLED\n$message"
            textSize = 13f
            setTextColor(android.graphics.Color.rgb(45, 92, 73))
            setPadding(14, 12, 14, 12)
            background = android.graphics.drawable.GradientDrawable().apply {
                setColor(android.graphics.Color.rgb(230, 245, 238))
                cornerRadius = 14f
            }
        }
        root.addView(notice)
        addText(root, "MARKET", 12f)
        addActionCard(root, "Market quotes • snapshot", "REST quote snapshot — not a verified live feed", ::loadLiveMarketDashboard)
        addActionCard(root, "Options chain • snapshot", "REST option-chain snapshot — not live ticks", ::loadFyersOptionChain)
        addText(root, "SCANNERS & ALERTS", 12f)
        addActionCard(root, "Market scanner history", "Review saved scanner results") {
            showDetailScreen("Scanner history")
            loadBackendSection("/scanner/history?limit=50", "Scanner history")
        }
        addActionCard(root, "Technical scan alerts", "Review historical technical alerts") {
            showDetailScreen("Technical alerts")
            loadBackendSection("/scanner/alerts?limit=50", "Technical scan alerts")
        }
        addText(root, "FYERS CONNECTION", 12f)
        addActionCard(root, "Stream status", "Check connection and received market ticks", ::loadStreamStatus)
        addActionCard(root, "Start read-only stream", "Connect market data only — no orders") {
            android.app.AlertDialog.Builder(this@MainActivity)
                .setTitle("Start FYERS market-data stream?")
                .setMessage("Connect read-only market data for NSE:RELIANCE-EQ? This does not place orders. Start only during an open market session.")
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Start") { _, _ -> startFyersStream() }.show()
        }
        addActionCard(root, "Stop FYERS stream", "Disconnect the market-data stream", ::stopFyersStream)
        addActionCard(root, "Refresh device registration", "Refresh private notification registration", ::registerCurrentDevice)
        addActionCard(root, "Admin: Refresh BSE instruments", "Securely refresh the BSE cash instrument catalogue", ::refreshBseInstruments)
        addActionCard(root, "Sign out", "Sign out of this device") {
            auth.signOut()
            currentScreen = "login"
            showLogin()
        }
        setScrollableContent(root)
    }

    private fun refreshBseInstruments() {
        val user = auth.currentUser
        if (user == null) {
            status.text = "Please sign in again before refreshing BSE instruments."
            return
        }
        showDetailScreen("BSE instrument refresh", "Checking administrator session…")
        user.getIdToken(false).addOnSuccessListener { tokenResult ->
            val token = tokenResult.token
            if (token.isNullOrBlank()) {
                status.text = "Could not obtain a secure Firebase session. Please sign in again."
                return@addOnSuccessListener
            }
            thread {
                val result = try {
                    val connection = (URL("$backendBase/instruments/refresh/bse-cm").openConnection() as HttpURLConnection).apply {
                        requestMethod = "POST"
                        connectTimeout = 20000
                        readTimeout = 120000
                        setRequestProperty("Authorization", "Bearer $token")
                    }
                    val code = connection.responseCode
                    val response = (if (code in 200..299) connection.inputStream else connection.errorStream)
                        ?.bufferedReader()?.use { it.readText() } ?: ""
                    if (code in 200..299) Pair(true, response) else Pair(false, "HTTP $code")
                } catch (_: Exception) {
                    Pair(false, "Could not reach the backend. Please retry.")
                }
                runOnUiThread {
                    if (result.first) {
                        status.text = try {
                            val json = JSONObject(result.second)
                            val sources = json.optJSONObject("sources")
                            val bse = sources?.optJSONObject("BSE_CM")
                            "BSE cash instrument refresh completed.\n" +
                                "Status: ${bse?.optString("status", "UNKNOWN")}\n" +
                                "Instrument count: ${bse?.optInt("instrument_count", 0) ?: 0}\n" +
                                "Storage: ${json.optString("storage", "UNKNOWN")}\n\n" +
                                "This refresh updates reference instruments only; it does not place orders."
                        } catch (_: Exception) {
                            "BSE instrument refresh request completed. Check instrument status for the imported count."
                        }
                    } else {
                        status.text = "BSE instrument refresh failed: ${result.second}. Only the configured Firebase administrator can run this action."
                    }
                }
            }
        }.addOnFailureListener {
            status.text = "Firebase session unavailable. Please sign in again."
        }
    }

    private fun loadLiveMarketDashboard() {
        showDetailScreen("Live market", "Fetching FYERS quote snapshot…")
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
                connection.disconnect()
                if (code !in 200..299) {
                    Pair(false, "HTTP $code")
                } else {
                    // Overlay only genuinely fresh WebSocket ticks; keep REST snapshots for all other symbols.
                    val snapshot = JSONObject(response)
                    val quotes = snapshot.optJSONObject("normalized")?.optJSONArray("quotes")
                    var liveCount = 0
                    if (quotes != null) {
                        for (i in 0 until quotes.length()) {
                            val quote = quotes.optJSONObject(i) ?: continue
                            val symbol = quote.optString("symbol")
                            if (symbol.isBlank()) continue
                            try {
                                val tickConnection = (URL("$backendBase/market-data/stream/latest?symbol=${android.net.Uri.encode(symbol)}").openConnection() as HttpURLConnection).apply {
                                    requestMethod = "GET"
                                    connectTimeout = 5000
                                    readTimeout = 5000
                                }
                                val tickCode = tickConnection.responseCode
                                val tickBody = (if (tickCode in 200..299) tickConnection.inputStream else tickConnection.errorStream)
                                    ?.bufferedReader()?.use { it.readText() } ?: ""
                                tickConnection.disconnect()
                                if (tickCode in 200..299) {
                                    val tick = JSONObject(tickBody).optJSONObject("data")
                                    val raw = tick?.optJSONObject("raw")
                                    if (tick != null && raw != null && tick.optString("freshness") == "FRESH" && tick.has("ltp")) {
                                        quote.put("last_price", tick.optDouble("ltp"))
                                        quote.put("change_percent", raw.optDouble("chp"))
                                        quote.put("open", raw.opt("open_price"))
                                        quote.put("high", raw.opt("high_price"))
                                        quote.put("low", raw.opt("low_price"))
                                        quote.put("volume", raw.opt("vol_traded_today"))
                                        quote.put("data_source", "FYERS_WEBSOCKET")
                                        quote.put("market_time", tick.optString("market_time"))
                                        quote.put("received_at", tick.optString("received_at"))
                                        liveCount++
                                    }
                                }
                            } catch (_: Exception) {
                                // A missing/stale tick must remain visibly a REST snapshot.
                            }
                        }
                    }
                    snapshot.put("live_tick_count", liveCount)
                    Pair(true, snapshot.toString())
                }
            } catch (_: Exception) {
                Pair(false, "Could not reach FYERS market-data API.")
            }
            runOnUiThread {
                if (result.first) renderLiveMarketDashboard(result.second)
                else status.text = "Live market dashboard unavailable: ${result.second}"
            }
        }
    }

    private fun renderLiveMarketDashboard(body: String) {
        try {
            val json = JSONObject(body)
            val normalized = json.optJSONObject("normalized")
            val quotes = normalized?.optJSONArray("quotes")
            root.removeView(status)
            val liveCount = json.optInt("live_tick_count", 0)
            val quoteCount = quotes?.length() ?: 0
            val heading = if (liveCount > 0) "FYERS MARKET DATA • LIVE + SNAPSHOT" else "FYERS MARKET DATA • REST SNAPSHOT • NOT LIVE"
            addText(root, heading, 13f)
            val freshness = TextView(this).apply {
                text = "LIVE WEBSOCKET INSTRUMENTS: $liveCount / $quoteCount\nOTHER INSTRUMENTS: REST SNAPSHOT ONLY\nREST RECEIVED: ${json.optString("received_at", "N/A")}\nA live label requires a fresh WebSocket tick."
                textSize = 12f
                setTextColor(android.graphics.Color.rgb(125, 83, 25))
                setPadding(14, 12, 14, 12)
                background = android.graphics.drawable.GradientDrawable().apply {
                    setColor(android.graphics.Color.rgb(255, 246, 224))
                    cornerRadius = 14f
                }
            }
            root.addView(freshness)
            root.addView(Button(this).apply { text = "Refresh quotes"; setOnClickListener { loadLiveMarketDashboard() } })
            if (quotes == null || quotes.length() == 0) {
                addText(root, "No quote rows returned. Check symbol availability and FYERS permissions.")
                return
            }
            for (i in 0 until quotes.length()) {
                val item = quotes.optJSONObject(i) ?: continue
                val card = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(16, 14, 16, 14)
                    background = android.graphics.drawable.GradientDrawable().apply {
                        setColor(android.graphics.Color.WHITE)
                        cornerRadius = 16f
                        setStroke(1, android.graphics.Color.rgb(225, 231, 239))
                    }
                }
                val symbol = item.optString("symbol", "Unknown").removePrefix("NSE:")
                card.addView(TextView(this).apply {
                    text = symbol
                    textSize = 15f
                    setTypeface(null, android.graphics.Typeface.BOLD)
                    setTextColor(android.graphics.Color.rgb(35, 48, 67))
                })
                val change = item.optDouble("change_percent", 0.0)
                card.addView(TextView(this).apply {
                    val isLive = item.optString("data_source") == "FYERS_WEBSOCKET"
                    text = "${if (isLive) "LIVE" else "SNAPSHOT"} LTP  ₹${item.opt("last_price") ?: "N/A"}     ${if (change >= 0) "+" else ""}${item.opt("change_percent") ?: "N/A"}%"
                    textSize = 19f
                    setTypeface(null, android.graphics.Typeface.BOLD)
                    setTextColor(if (change >= 0) android.graphics.Color.rgb(20, 130, 83) else android.graphics.Color.rgb(190, 55, 55))
                    setPadding(0, 8, 0, 8)
                })
                card.addView(TextView(this).apply {
                    text = "OPEN  ${item.opt("open") ?: "—"}     HIGH  ${item.opt("high") ?: "—"}\nLOW  ${item.opt("low") ?: "—"}     VOLUME  ${item.opt("volume") ?: "—"}"
                    textSize = 13f
                    setTextColor(android.graphics.Color.rgb(90, 102, 118))
                })
                if (item.optString("data_source") == "FYERS_WEBSOCKET") {
                    card.addView(TextView(this).apply {
                        text = "Exchange time: ${item.optString("market_time", "—")}\nTick received: ${item.optString("received_at", "—")}"
                        textSize = 11f
                        setTextColor(android.graphics.Color.rgb(20, 130, 83))
                    })
                }
                root.addView(card, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = 10 })
            }
        } catch (_: Exception) {
            status.text = "Could not read FYERS quote response. Please refresh and try again."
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
        showDetailScreen("NIFTY options chain", "Fetching option chain and Greeks…")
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
                if (result.first) renderFyersOptionChain(result.second)
                else status.text = "Futures & options chain unavailable: ${result.second}"
            }
        }
    }

    private fun subscribeFyersOptionSymbols(symbols: List<String>) {
        val uniqueSymbols = symbols.map { it.trim().uppercase() }.filter { it.isNotBlank() }.distinct()
        if (uniqueSymbols.isEmpty()) return
        val user = auth.currentUser
        if (user == null) {
            runOnUiThread { addText(root, "LIVE OPTIONS: Sign in again to subscribe contracts.", 12f) }
            return
        }
        user.getIdToken(false).addOnSuccessListener { tokenResult ->
            val idToken = tokenResult.token ?: return@addOnSuccessListener
            thread {
                val result = try {
                    val connection = (URL("$backendBase/market-data/stream/fyers/subscribe").openConnection() as HttpURLConnection).apply {
                        requestMethod = "POST"
                        connectTimeout = 10000
                        readTimeout = 15000
                        doOutput = true
                        setRequestProperty("Content-Type", "application/json")
                        setRequestProperty("Authorization", "Bearer $idToken")
                    }
                    val body = JSONObject().put("symbols", org.json.JSONArray(uniqueSymbols)).put("mode", "SymbolUpdate").toString()
                    connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                    val code = connection.responseCode
                    val response = (if (code in 200..299) connection.inputStream else connection.errorStream)
                        ?.bufferedReader()?.use { it.readText() } ?: ""
                    connection.disconnect()
                    if (code in 200..299) {
                        val data = JSONObject(response)
                        Pair(true, "FYERS option subscription requested: ${data.optInt("symbols_added")} added; ${data.optInt("symbols_total")} total. Waiting for fresh ticks.")
                    } else Pair(false, "FYERS option subscription failed (HTTP $code).")
                } catch (_: Exception) {
                    Pair(false, "Could not request live FYERS option subscriptions.")
                }
                runOnUiThread {
                    if (currentScreen == "detail") addText(root, result.second, 12f)
                }
            }
        }.addOnFailureListener {
            runOnUiThread { addText(root, "Could not obtain Firebase session. Sign in again.", 12f) }
        }
    }

    private fun renderFyersOptionChain(body: String) {
        try {
            val envelope = JSONObject(body)
            val data = envelope.optJSONObject("payload")?.optJSONObject("data")
            val chain = data?.optJSONArray("optionsChain")
            val expiries = data?.optJSONArray("expiryData")
            val optionSymbols = mutableListOf<String>()
            if (chain != null) {
                for (i in 0 until chain.length()) {
                    val contract = chain.optJSONObject(i) ?: continue
                    val type = contract.optString("option_type").uppercase()
                    val symbol = contract.optString("symbol")
                    if ((type == "CE" || type == "PE") && symbol.isNotBlank()) optionSymbols.add(symbol)
                }
            }
            subscribeFyersOptionSymbols(optionSymbols)
            root.removeView(status)
            val feedHeading = TextView(this).apply {
                text = "NIFTY OPTIONS • SUBSCRIBING TO LIVE FEED"
                textSize = 13f
                setTypeface(null, android.graphics.Typeface.BOLD)
                setTextColor(android.graphics.Color.rgb(35, 45, 60))
                setPadding(0, 8, 0, 8)
            }
            optionFeedStatusView = feedHeading
            optionPriceViews.clear()
            optionSnapshotPrices.clear()
            root.addView(feedHeading)
            val info = TextView(this).apply {
                text = "SOURCE: FYERS REST OPTION CHAIN\nDATA STATUS: SNAPSHOT — NOT LIVE\nFreshness: ${envelope.optString("freshness", "UNKNOWN")}\nReceived: ${envelope.optString("received_at", "N/A")}\nReceipt time is not the exchange last-trade time."
                textSize = 12f
                setTextColor(android.graphics.Color.rgb(125, 83, 25))
                setPadding(14, 12, 14, 12)
                background = android.graphics.drawable.GradientDrawable().apply {
                    setColor(android.graphics.Color.rgb(255, 246, 224))
                    cornerRadius = 14f
                }
            }
            root.addView(info)
            optionPollDiagnosticView = TextView(this).apply {
                text = "AUTO-REFRESH: starting…"
                textSize = 12f
                setTextColor(android.graphics.Color.rgb(70, 85, 105))
                setPadding(4, 8, 4, 8)
            }
            root.addView(optionPollDiagnosticView)
            root.addView(Button(this).apply { text = "Refresh option chain"; setOnClickListener { loadFyersOptionChain() } })
            if (expiries != null && expiries.length() > 0) {
                addText(root, "AVAILABLE EXPIRIES", 12f)
                for (i in 0 until minOf(expiries.length(), 4)) {
                    val e = expiries.optJSONObject(i) ?: continue
                    addActionCard(root, e.optString("date", "Expiry"), "Upcoming expiry") { }
                }
            }
            addText(root, "OPTION CONTRACTS", 12f)
            if (chain == null || chain.length() == 0) {
                addText(root, "No option contracts returned. Check FYERS F&O data permissions.")
                return
            }
            for (i in 0 until chain.length()) {
                val item = chain.optJSONObject(i) ?: continue
                if (item.optInt("strike_price", -1) < 0) continue
                val type = item.optString("option_type", "—").uppercase()
                val isCall = type.contains("CE")
                val card = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(16, 14, 16, 14)
                    background = android.graphics.drawable.GradientDrawable().apply {
                        setColor(if (isCall) android.graphics.Color.rgb(235, 246, 255) else android.graphics.Color.rgb(255, 240, 241))
                        cornerRadius = 16f
                        setStroke(1, if (isCall) android.graphics.Color.rgb(190, 220, 245) else android.graphics.Color.rgb(245, 205, 210))
                    }
                }
                val greek = item.optJSONObject("greeks")
                card.addView(TextView(this).apply {
                    text = "${item.opt("strike_price")}  •  $type"
                    textSize = 16f
                    setTypeface(null, android.graphics.Typeface.BOLD)
                    setTextColor(android.graphics.Color.rgb(35, 48, 67))
                })
                val contractSymbol = item.optString("symbol")
                val snapshotLtp = item.opt("ltp")?.toString() ?: "—"
                optionSnapshotPrices[contractSymbol] = snapshotLtp
                val priceView = TextView(this).apply {
                    text = "SNAPSHOT LTP  $snapshotLtp\nOPEN INTEREST  ${item.opt("oi") ?: "—"}\nOI CHANGE  ${item.opt("oich") ?: "—"}"
                    textSize = 14f
                    setTextColor(android.graphics.Color.rgb(55, 68, 84))
                    setPadding(0, 7, 0, 5)
                }
                if (contractSymbol.isNotBlank()) optionPriceViews[contractSymbol] = priceView
                card.addView(priceView)
                card.addView(TextView(this).apply {
                    text = "IV  ${greek?.opt("iv") ?: "—"}     DELTA  ${greek?.opt("delta") ?: "—"}\nGAMMA  ${greek?.opt("gamma") ?: "—"}\nTheta  ${greek?.opt("theta") ?: "—"}\nVEGA  ${greek?.opt("vega") ?: "—"}"
                    textSize = 12f
                    setTextColor(android.graphics.Color.rgb(90, 102, 118))
                })
                root.addView(card, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = 10 })
            }
            addText(root, "Read-only data. No orders are placed.", 12f)
            startOptionTickPolling()
        } catch (_: Exception) {
            status.text = "Could not read FYERS option-chain response. Please refresh and try again."
        }
    }


    private fun stopOptionTickPolling() {
        optionPollingRunnable?.let { optionTickHandler.removeCallbacks(it) }
        optionPollingRunnable = null
        optionPollInFlight = false
        optionPriceViews.clear()
        optionSnapshotPrices.clear()
        optionFeedStatusView = null
        optionPollDiagnosticView = null
    }

    private fun startOptionTickPolling() {
        optionPollingRunnable?.let { optionTickHandler.removeCallbacks(it) }
        optionPollingRunnable = null
        optionPollInFlight = false
        if (optionPriceViews.isEmpty()) return
        val poll = object : Runnable {
            override fun run() {
                if (currentScreen != "detail" || optionPriceViews.isEmpty() || optionPollInFlight) {
                    if (currentScreen == "detail" && optionPriceViews.isNotEmpty()) optionTickHandler.postDelayed(this, 3000)
                    return
                }
                optionPollInFlight = true
                thread {
                    val result = try {
                        val connection = (URL("$backendBase/market-data/stream/latest").openConnection() as HttpURLConnection).apply {
                            requestMethod = "GET"
                            connectTimeout = 5000
                            readTimeout = 7000
                        }
                        val code = connection.responseCode
                        val body = (if (code in 200..299) connection.inputStream else connection.errorStream)
                            ?.bufferedReader()?.use { it.readText() } ?: ""
                        connection.disconnect()
                        if (code in 200..299) Pair(true, body) else Pair(false, "HTTP $code")
                    } catch (_: Exception) {
                        Pair(false, "")
                    }
                    runOnUiThread {
                        optionPollInFlight = false
                        val checkedAt = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US).format(java.util.Date())
                        if (currentScreen == "detail" && result.first) {
                            try {
                                val ticks = JSONObject(result.second).optJSONObject("data")
                                var freshCount = 0
                                for ((symbol, view) in optionPriceViews) {
                                    val tick = ticks?.optJSONObject(symbol)
                                    val isFresh = tick != null &&
                                        tick.optString("provider").equals("fyers", true) &&
                                        tick.optString("freshness") == "FRESH" &&
                                        tick.optDouble("ltp", 0.0) > 0
                                    if (isFresh) {
                                        val ltp = tick!!.optDouble("ltp")
                                        val marketTime = tick.optString("market_time", "N/A")
                                        view.text = "LIVE LTP  ₹${String.format(java.util.Locale.US, "%.2f", ltp)}\nOPEN INTEREST  — (REST snapshot)\nOI CHANGE  — (REST snapshot)\nExchange time: $marketTime"
                                        view.setTextColor(android.graphics.Color.rgb(20, 125, 80))
                                        freshCount++
                                    } else {
                                        view.text = "SNAPSHOT LTP  ${optionSnapshotPrices[symbol] ?: "—"}\nLIVE TICK: WAITING / STALE\nOPEN INTEREST and Greeks: REST snapshot"
                                        view.setTextColor(android.graphics.Color.rgb(90, 102, 118))
                                    }
                                }
                                optionFeedStatusView?.text =
                                    if (freshCount == optionPriceViews.size) "NIFTY OPTIONS • LIVE WEBSOCKET • $freshCount/${optionPriceViews.size} CONTRACTS"
                                    else "NIFTY OPTIONS • LIVE + SNAPSHOT • $freshCount/${optionPriceViews.size} FRESH TICKS"
                                optionPollDiagnosticView?.text = "AUTO-REFRESH: last check $checkedAt • HTTP 200 • fresh contracts $freshCount/${optionPriceViews.size}"
                            } catch (_: Exception) {
                                optionFeedStatusView?.text = "NIFTY OPTIONS • WAITING FOR VERIFIED LIVE TICKS"
                                optionPollDiagnosticView?.text = "AUTO-REFRESH: $checkedAt • response parse failed"
                            }
                        } else if (currentScreen == "detail") {
                            optionPollDiagnosticView?.text = "AUTO-REFRESH: $checkedAt • request failed (${result.second})"
                        }
                        if (currentScreen == "detail" && optionPriceViews.isNotEmpty()) optionTickHandler.postDelayed(this, 3000)
                    }
                }
            }
        }
        optionPollingRunnable = poll
        optionTickHandler.post(poll)
    }

    private fun formatFyersOptionChain(body: String): String {
        return try {
            val envelope = JSONObject(body)
            val data = envelope.optJSONObject("payload")?.optJSONObject("data")
            val chain = data?.optJSONArray("optionsChain")
            val expiries = data?.optJSONArray("expiryData")
            val out = StringBuilder()
            out.append("NIFTY OPTIONS CHAIN\n")
            out.append("Snapshot received: ${envelope.optString("received_at", "N/A")}\n")
            out.append("Freshness: ${envelope.optString("freshness", "UNKNOWN")}\n")
            out.append("Call OI: ${data?.opt("callOi") ?: "N/A"} | Put OI: ${data?.opt("putOi") ?: "N/A"}\n")
            if (expiries != null && expiries.length() > 0) {
                out.append("Available expiries: ")
                for (i in 0 until expiries.length()) {
                    val expiry = expiries.optJSONObject(i) ?: continue
                    if (i > 0) out.append(", ")
                    out.append("${expiry.optString("date")} [${expiry.optString("expiry")}]")
                }
                out.append("\n")
            }
            out.append("Strike | Type | LTP | OI | OI change | IV | Delta | Theta\n")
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
                    out.append("${greeks?.opt("delta") ?: "N/A"} | ${greeks?.opt("theta") ?: "N/A"}\n")
                }
            }
            out.append("\nRead-only snapshot. No orders are placed.")
            out.toString()
        } catch (_: Exception) {
            "Could not read FYERS option-chain response. Please retry."
        }
    }

    private fun loadStreamStatus() {
        showDetailScreen("FYERS stream status", "Checking connection status…")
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
                            .put("symbols", org.json.JSONArray()
                                .put("NSE:NIFTY50-INDEX")
                                .put("NSE:NIFTYBANK-INDEX")
                                .put("NSE:RELIANCE-EQ")
                                .put("NSE:HDFCBANK-EQ")
                                .put("NSE:SBIN-EQ")
                                .put("NSE:TCS-EQ")
                                .put("NSE:INFY-EQ"))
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
