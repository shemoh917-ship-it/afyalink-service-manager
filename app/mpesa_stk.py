import os
import base64
import requests
from datetime import datetime
from zoneinfo import ZoneInfo


def normalize_phone(phone):
    phone = "".join(ch for ch in str(phone) if ch.isdigit())

    if phone.startswith("0") and len(phone) == 10:
        phone = "254" + phone[1:]
    elif phone.startswith("7") or phone.startswith("1"):
        if len(phone) == 9:
            phone = "254" + phone

    if len(phone) != 12 or not phone.startswith(("2547", "2541")):
        raise ValueError("Enter a valid Kenyan Safaricom number.")

    return phone


def get_access_token():
    environment = os.getenv("MPESA_ENVIRONMENT", "sandbox").lower()

    if environment == "sandbox":
        base_url = "https://sandbox.safaricom.co.ke"
    elif environment == "production":
        base_url = "https://api.safaricom.co.ke"
    else:
        raise ValueError("Invalid MPESA_ENVIRONMENT setting.")

    consumer_key = os.getenv("MPESA_CONSUMER_KEY", "").strip()
    consumer_secret = os.getenv("MPESA_CONSUMER_SECRET", "").strip()

    if not consumer_key or not consumer_secret:
        raise ValueError("Daraja Consumer Key or Consumer Secret is missing.")

    response = requests.get(
        base_url + "/oauth/v1/generate?grant_type=client_credentials",
        auth=(consumer_key, consumer_secret),
        timeout=25
    )
    response.raise_for_status()
    token = response.json().get("access_token")

    if not token:
        raise ValueError("Safaricom did not return an access token.")

    return token, base_url


def initiate_stk(phone, amount, account_reference, description):
    phone = normalize_phone(phone)

    shortcode = os.getenv("MPESA_SHORTCODE", "").strip()
    passkey = os.getenv("MPESA_PASSKEY", "").strip()
    callback_base = os.getenv("MPESA_CALLBACK_URL", "").strip().rstrip("/")
    callback_token = os.getenv("MPESA_CALLBACK_TOKEN", "").strip()

    if not shortcode or not passkey:
        raise ValueError("M-Pesa shortcode or passkey is missing.")

    if not callback_base.startswith("https://"):
        raise ValueError("A public HTTPS callback URL is required.")

    if not callback_token:
        raise ValueError("M-Pesa callback security token is missing.")

    token, base_url = get_access_token()

    timestamp = datetime.now(
        ZoneInfo("Africa/Nairobi")
    ).strftime("%Y%m%d%H%M%S")

    password = base64.b64encode(
        (shortcode + passkey + timestamp).encode("utf-8")
    ).decode("utf-8")

    callback_url = (
        callback_base + "/payments/mpesa/callback/" + callback_token
    )

    payload = {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": shortcode,
        "PhoneNumber": phone,
        "CallBackURL": callback_url,
        "AccountReference": account_reference[:12],
        "TransactionDesc": description[:13]
    }

    response = requests.post(
        base_url + "/mpesa/stkpush/v1/processrequest",
        json=payload,
        headers={"Authorization": "Bearer " + token},
        timeout=30
    )
    response.raise_for_status()

    result = response.json()

    if str(result.get("ResponseCode")) != "0":
        raise ValueError(
            result.get("ResponseDescription", "Safaricom rejected the request.")
        )

    return result
