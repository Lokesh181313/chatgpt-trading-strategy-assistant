package com.marketintelligence.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

private const val BACKEND_BASE_URL =
    "https://chatgpt-trading-strategy-assistant-y6ki.onrender.com"

private fun getBackend(path: String): Pair<Int, String> {
    val connection = URL("$BACKEND_BASE_URL$path").openConnection() as HttpURLConnection
    try {
        connection.requestMethod = "GET"
        connection.connectTimeout = 20000
        connection.readTimeout = 20000
        connection.setRequestProperty("Accept", "application/json")
        val code = connection.responseCode
        val body = (if (code in 200..299) connection.inputStream else connection.errorStream)
            ?.bufferedReader()?.use { it.readText() }.orEmpty()
        return code to body
    } finally {
        connection.disconnect()
    }
}

private fun prettyJson(raw: String): String = try {
    JSONObject(raw).toString(2)
} catch (_: Exception) {
    raw
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MarketIntelligenceApp() }
    }
}

@Composable
fun MarketIntelligenceApp() {
    var provider by remember { mutableStateOf("Groww") }
    var backendStatus by remember { mutableStateOf("Not checked yet") }
    var scannerData by remember { mutableStateOf("No scanner history loaded yet.") }
    var alertData by remember { mutableStateOf("No scan alerts loaded yet.") }
    var checking by remember { mutableStateOf(false) }
    var loadingScanner by remember { mutableStateOf(false) }
    var loadingAlerts by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun checkBackend() {
        scope.launch {
            checking = true
            backendStatus = try {
                withContext(Dispatchers.IO) {
                    val (code, body) = getBackend("/health")
                    if (code in 200..299) "Connected (HTTP $code): $body"
                    else "Backend returned HTTP $code: $body"
                }
            } catch (e: Exception) {
                "Connection failed: ${e.javaClass.simpleName}. Check internet and try again."
            }
            checking = false
        }
    }

    fun loadScannerHistory() {
        scope.launch {
            loadingScanner = true
            scannerData = try {
                withContext(Dispatchers.IO) {
                    val selected = provider.lowercase()
                    val (code, body) = getBackend("/scanner/history?limit=20&provider=$selected")
                    if (code in 200..299) prettyJson(body)
                    else "Request failed (HTTP $code): $body"
                }
            } catch (e: Exception) {
                "Could not load scanner history: ${e.javaClass.simpleName}"
            }
            loadingScanner = false
        }
    }

    fun loadScanAlerts() {
        scope.launch {
            loadingAlerts = true
            alertData = try {
                withContext(Dispatchers.IO) {
                    val selected = provider.lowercase()
                    val (code, body) = getBackend("/scanner/alerts?limit=20&provider=$selected")
                    if (code in 200..299) prettyJson(body)
                    else "Request failed (HTTP $code): $body"
                }
            } catch (e: Exception) {
                "Could not load scan alerts: ${e.javaClass.simpleName}"
            }
            loadingAlerts = false
        }
    }

    MaterialTheme {
        Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
            LazyColumn(
                modifier = Modifier.fillMaxSize().padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                item {
                    Text("MARKET INTELLIGENCE", style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.height(6.dp))
                    Text("Your market, one view.", style = MaterialTheme.typography.headlineMedium)
                    Text("Indian equities • Research • Alerts", style = MaterialTheme.typography.bodyMedium)
                }
                item {
                    Card {
                        Column(Modifier.padding(16.dp)) {
                            Text("Broker connection", style = MaterialTheme.typography.titleMedium)
                            Spacer(Modifier.height(10.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                FilterChip(selected = provider == "Groww",
                                    onClick = { provider = "Groww" }, label = { Text("Groww") })
                                FilterChip(selected = provider == "FYERS",
                                    onClick = { provider = "FYERS" }, label = { Text("FYERS") })
                            }
                            Text("Selected: $provider", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
                item {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp)) {
                            Text("Backend connection", style = MaterialTheme.typography.titleMedium)
                            Spacer(Modifier.height(8.dp))
                            Text(backendStatus, style = MaterialTheme.typography.bodyMedium)
                            Spacer(Modifier.height(10.dp))
                            Button(onClick = { checkBackend() }, enabled = !checking) {
                                if (checking) CircularProgressIndicator() else Text("Check backend connection")
                            }
                        }
                    }
                }
                item {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp)) {
                            Text("Market scanner history", style = MaterialTheme.typography.titleMedium)
                            Text("Loads the latest saved historical scan records for $provider. These are not live prices.",
                                style = MaterialTheme.typography.bodySmall)
                            Spacer(Modifier.height(8.dp))
                            Button(onClick = { loadScannerHistory() }, enabled = !loadingScanner) {
                                if (loadingScanner) CircularProgressIndicator() else Text("Load scanner history")
                            }
                            Spacer(Modifier.height(8.dp))
                            Text(scannerData, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
                item {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp)) {
                            Text("Technical scan alerts", style = MaterialTheme.typography.titleMedium)
                            Text("Historical screening alerts requiring manual review; not live trade instructions.",
                                style = MaterialTheme.typography.bodySmall)
                            Spacer(Modifier.height(8.dp))
                            Button(onClick = { loadScanAlerts() }, enabled = !loadingAlerts) {
                                if (loadingAlerts) CircularProgressIndicator() else Text("Load scan alerts")
                            }
                            Spacer(Modifier.height(8.dp))
                            Text(alertData, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
                item { DashboardCard("Private alerts", "Firebase sign-in and secure push notifications are a later integration step.") }
                item { DashboardCard("Watchlist", "Your selected NSE/BSE symbols will appear here.") }
                item {
                    Text("Read-only development build", style = MaterialTheme.typography.titleSmall)
                    Text("Scanner history and alerts are historical records. Broker feeds, live prices and order placement are not connected here.",
                        style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

@Composable
private fun DashboardCard(title: String, detail: String) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)
    ) {
        Column(Modifier.padding(16.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(6.dp))
            Text(detail, style = MaterialTheme.typography.bodyMedium)
        }
    }
}
