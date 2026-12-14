import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException

import app as api


class AdminInstrumentRefreshApiTests(unittest.TestCase):
    def test_refresh_locked_without_admin_uid_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException) as raised:
                api.refresh_bse_cm_instrument_master(user_id="firebase-admin-uid")
        self.assertEqual(raised.exception.status_code, 503)

    def test_non_admin_firebase_user_is_forbidden(self):
        with patch.dict(os.environ, {"INSTRUMENT_MASTER_ADMIN_UID": "firebase-admin-uid"}):
            with self.assertRaises(HTTPException) as raised:
                api.refresh_bse_cm_instrument_master(user_id="another-firebase-uid")
        self.assertEqual(raised.exception.status_code, 403)

    def test_admin_refreshes_only_bse_cash_master(self):
        with patch.dict(os.environ, {"INSTRUMENT_MASTER_ADMIN_UID": "firebase-admin-uid"}):
            with patch.object(api.instrument_master, "refresh_fyers") as refresh:
                with patch.object(api.instrument_master, "status", return_value={"BSE_CM": "READY"}):
                    result = api.refresh_bse_cm_instrument_master(user_id="firebase-admin-uid")
        refresh.assert_called_once_with(["BSE_CM"])
        self.assertEqual(result, {"BSE_CM": "READY"})


if __name__ == "__main__":
    unittest.main()
