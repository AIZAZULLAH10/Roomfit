"""JazzCash request signing and response verification (app/services/jazzcash.py)."""

import hashlib
import hmac
from datetime import datetime

from app.services import jazzcash

SALT = "testsalt12"
NOW = datetime(2026, 10, 6, 14, 30, 0, tzinfo=jazzcash.PKT)


def _request(**overrides):
    args = dict(merchant_id="MC00001", password="pw", salt=SALT,
                return_url="http://127.0.0.1:8000/api/payment/callback",
                order_id=17, amount_rupees=202500, txn_ref="T20261006143000123",
                description="SmartRoomMatch order 17", now=NOW)
    args.update(overrides)
    return jazzcash.build_request(**args)


class TestSecureHash:
    def test_matches_the_documented_rule(self):
        fields = {"pp_b": "2", "pp_a": "1", "ppmpf_1": "x", "pp_empty": "", "other": "ignored"}
        # Sorted names: pp_a, pp_b, ppmpf_1 ('_' sorts before 'm'); empty and
        # non-pp fields are left out; the salt leads.
        message = f"{SALT}&1&2&x"
        expected = hmac.new(SALT.encode(), message.encode(), hashlib.sha256).hexdigest().upper()
        assert jazzcash.secure_hash(fields, SALT) == expected

    def test_ignores_its_own_hash_field(self):
        fields = {"pp_a": "1"}
        signed = dict(fields, pp_SecureHash="ANYTHING")
        assert jazzcash.secure_hash(signed, SALT) == jazzcash.secure_hash(fields, SALT)


class TestRequest:
    def test_amount_is_in_paisa(self):
        assert _request()["pp_Amount"] == "20250000"
        assert jazzcash.to_paisa(99.995) == "10000"

    def test_times_are_pakistan_time(self):
        req = _request()
        assert req["pp_TxnDateTime"] == "20261006143000"
        assert req["pp_TxnExpiryDateTime"] == "20261007143000"

    def test_order_round_trips_through_bill_reference(self):
        assert jazzcash.order_id_from_bill_reference(_request()["pp_BillReference"]) == 17
        assert jazzcash.order_id_from_bill_reference("ORDER17; DROP") is None

    def test_description_is_stripped_of_punctuation(self):
        req = _request(description="Sofa & table — #17!")
        assert req["pp_Description"] == "Sofa   table    17"

    def test_request_is_signed_and_verifies(self):
        req = _request()
        assert req["pp_SecureHash"] and jazzcash.verify(req, SALT)


class TestVerify:
    def _response(self, **fields):
        resp = {"pp_ResponseCode": "000", "pp_ResponseMessage": "Thank you for Using JazzCash",
                "pp_TxnRefNo": "T20261006143000123", "pp_Amount": "20250000",
                "pp_BillReference": "ORDER17", **fields}
        resp["pp_SecureHash"] = jazzcash.secure_hash(resp, SALT)
        return resp

    def test_genuine_response_passes(self):
        assert jazzcash.verify(self._response(), SALT)

    def test_lowercase_hash_still_passes(self):
        resp = self._response()
        resp["pp_SecureHash"] = resp["pp_SecureHash"].lower()
        assert jazzcash.verify(resp, SALT)

    def test_tampered_code_fails(self):
        resp = self._response(pp_ResponseCode="199")
        resp["pp_ResponseCode"] = "000"
        assert not jazzcash.verify(resp, SALT)

    def test_wallet_response_signed_with_the_bank_id_it_omits(self):
        # JazzCash signs a wallet result as if pp_BankID were still "TBANK",
        # then sends the field back empty.
        resp = self._response(pp_TxnType="MWALLET", pp_BankID=jazzcash.BANK_ID)
        resp["pp_BankID"] = ""
        assert jazzcash.verify(resp, SALT)

    def test_filling_in_the_bank_id_does_not_rescue_a_forgery(self):
        resp = self._response(pp_BankID=jazzcash.BANK_ID)
        resp["pp_BankID"] = ""
        resp["pp_ResponseCode"] = "199"
        assert not jazzcash.verify(resp, SALT)

    def test_wrong_salt_or_missing_hash_fails(self):
        assert not jazzcash.verify(self._response(), "othersalt")
        unsigned = self._response()
        del unsigned["pp_SecureHash"]
        assert not jazzcash.verify(unsigned, SALT)


def test_txn_refs_are_short_and_distinct():
    refs = {jazzcash.new_txn_ref(NOW) for _ in range(50)}
    assert all(r.startswith("T20261006143000") and len(r) <= 20 for r in refs)
    assert len(refs) > 40
