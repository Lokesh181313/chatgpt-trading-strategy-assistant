import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ApiSafetyTests(unittest.TestCase):
    def test_application_has_no_c_trader_import_or_startup(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        tree = ast.parse(source)

        imported_modules = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.append(node.module)

        self.assertFalse(
            any("ctrader" in module.lower() for module in imported_modules),
            "The application must not import the retired cTrader client.",
        )
        self.assertNotIn("init_client", source)

    def test_broker_order_and_position_routes_are_not_exposed(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        forbidden_routes = (
            "/place-order",
            "/placeOrder",
            "/open-positions",
            "/pending-orders",
            "/modify-order",
            "/cancel-order",
        )
        for route in forbidden_routes:
            self.assertNotIn(route, source)

    def test_risk_preview_is_read_only_and_never_authorizes_trading(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        engine = (ROOT / "risk_engine.py").read_text(encoding="utf-8")
        self.assertIn('@app.post("/risk/preview")', source)
        self.assertIn("preview_long_trade(data.dict())", source)
        self.assertIn('"trade_decision_allowed": False', engine)
        self.assertNotIn('@app.post("/place-order")', source)

    def test_persistent_journal_routes_require_bearer_auth(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        store = (ROOT / "journal_store.py").read_text(encoding="utf-8")
        self.assertIn('@app.post("/journal/records")', source)
        self.assertIn('@app.get("/journal/records")', source)
        self.assertIn('@app.post("/journal/events")', source)
        self.assertIn('@app.get("/journal/state")', source)
        self.assertIn("append_trade_event", source)
        self.assertIn("reconstruct_trades", source)
        self.assertIn("require_journal_token(authorization)", source)
        self.assertIn("secrets.compare_digest", source)
        self.assertIn("UNIQUE", store)
        self.assertIn("append-only", store)

    def test_journal_snapshot_is_stateless_and_non_authorizing(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        ledger = (ROOT / "journal_ledger.py").read_text(encoding="utf-8")
        self.assertIn('@app.post("/journal/portfolio-snapshot")', source)
        self.assertIn("build_portfolio_snapshot(data.dict())", source)
        self.assertIn('"CALLER_SUPPLIED_UNVERIFIED"', ledger)
        self.assertIn('"trade_decision_allowed": False', ledger)
        self.assertIn("No persistence or broker sync is performed", ledger)

    def test_portfolio_guardrails_are_preview_only(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        engine = (ROOT / "portfolio_risk.py").read_text(encoding="utf-8")
        self.assertIn('@app.post("/risk/portfolio-check")', source)
        self.assertIn("check_portfolio_limits(data.dict())", source)
        self.assertIn('"trade_decision_allowed": False', engine)
        self.assertIn("does not fetch or persist account/journal state", engine)

    def test_market_data_is_explicitly_unconfigured_and_read_only(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        client_source = (ROOT / "groww_client.py").read_text(encoding="utf-8")
        self.assertIn('"connected": False', client_source)
        self.assertIn('"market_data_available": False', client_source)
        self.assertIn('"mode": "read_only"', client_source)
        self.assertIn('"order_execution_enabled": False', source)
        self.assertIn('GROWW_ACCESS_TOKEN', client_source)

    def test_market_regime_endpoint_is_unique_and_research_only(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        schema = (ROOT / "gpt-schema.yaml").read_text(encoding="utf-8")
        self.assertEqual(source.count('@app.post("/research/market-regime")'), 1)
        self.assertIn("return classify_market_regime(**data.dict())", source)
        self.assertEqual(schema.count("  /research/market-regime:"), 1)
        self.assertIn("trade_decision_allowed", source)

    def test_strategy_shortlist_is_research_only(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        selector = (ROOT / "strategy_selector.py").read_text(encoding="utf-8")
        schema = (ROOT / "gpt-schema.yaml").read_text(encoding="utf-8")
        self.assertEqual(source.count('@app.post("/research/strategy-shortlist")'), 1)
        self.assertIn("select_strategy_shortlist(data.regime, data.direction, data.candidates)", source)
        self.assertIn('"trade_decision_allowed": False', selector)
        self.assertIn("WAIT_NO_TRADE", selector)
        self.assertEqual(schema.count("  /research/strategy-shortlist:"), 1)

    def test_playbook_library_endpoint_is_read_only_research(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        schema = (ROOT / "gpt-schema.yaml").read_text(encoding="utf-8")
        library = (ROOT / "strategy_library.py").read_text(encoding="utf-8")
        self.assertEqual(source.count('@app.get("/research/playbooks")'), 1)
        self.assertIn("return list_research_playbooks()", source)
        self.assertEqual(schema.count("  /research/playbooks:"), 1)
        self.assertIn("UNVALIDATED_HYPOTHESIS", library)
        self.assertIn("all_live_approved", library)

    def test_rsi_bollinger_backtest_endpoint_is_research_only(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        schema = (ROOT / "gpt-schema.yaml").read_text(encoding="utf-8")
        engine = (ROOT / "strategy_backtests.py").read_text(encoding="utf-8")
        self.assertEqual(source.count('@app.post("/research/backtest/rsi-bollinger")'), 1)
        self.assertIn("run_rsi_bollinger_mean_reversion(**data.dict())", source)
        self.assertIn('"trade_decision_allowed": False', engine)
        self.assertEqual(schema.count("  /research/backtest/rsi-bollinger:"), 1)

    def test_moving_average_backtest_endpoint_is_research_only(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        schema = (ROOT / "gpt-schema.yaml").read_text(encoding="utf-8")
        engine = (ROOT / "strategy_backtests.py").read_text(encoding="utf-8")
        self.assertEqual(source.count('@app.post("/research/backtest/moving-average-pullback")'), 1)
        self.assertIn("run_moving_average_pullback(**data.dict())", source)
        self.assertIn('"trade_decision_allowed": False', engine)
        self.assertEqual(schema.count("  /research/backtest/moving-average-pullback:"), 1)


    def test_dataset_quality_endpoint_is_research_only(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        schema = (ROOT / "gpt-schema.yaml").read_text(encoding="utf-8")
        engine = (ROOT / "dataset_quality.py").read_text(encoding="utf-8")
        self.assertEqual(source.count('@app.post("/research/datasets/validate")'), 1)
        self.assertIn("inspect_candle_dataset(data.candles, data.timeframe, data.expected_timestamps)", source)
        self.assertEqual(schema.count("  /research/datasets/validate:"), 1)
        self.assertIn("NO_EXCHANGE_CALENDAR_ASSUMED", engine)
        self.assertIn('"trade_decision_allowed": False', engine)

    def test_backtest_comparison_endpoint_requires_matched_research_context(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        schema = (ROOT / "gpt-schema.yaml").read_text(encoding="utf-8")
        engine = (ROOT / "research_comparison.py").read_text(encoding="utf-8")
        self.assertEqual(source.count('@app.post("/research/backtest/compare")'), 1)
        self.assertIn("compare_backtest_results(data.results)", source)
        self.assertIn('"trade_decision_allowed": False', engine)
        self.assertEqual(schema.count("  /research/backtest/compare:"), 1)


if __name__ == "__main__":
    unittest.main()
