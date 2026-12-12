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
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.FilterChip
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MarketIntelligenceApp() }
    }
}

@Composable
fun MarketIntelligenceApp() {
    var provider by remember { mutableStateOf("Groww") }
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
                    Text("Indian equities • Research • Alerts",
                        style = MaterialTheme.typography.bodyMedium)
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
                item { DashboardCard("Market scanner", "Your ranked technical setups will appear here.") }
                item { DashboardCard("Private alerts", "Firebase sign-in and push notifications will be connected next.") }
                item { DashboardCard("Watchlist", "Your selected NSE/BSE symbols will appear here.") }
                item {
                    Text("Development preview", style = MaterialTheme.typography.titleSmall)
                    Text("No live prices or trading actions are connected in this first build.",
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
