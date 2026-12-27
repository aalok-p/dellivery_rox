from typing import Any

Locale = str
LABELS: dict[str, dict[str, str]] = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}
MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "contact": (
            "Hi {name}, this is Dellivery support. We could not deliver your "
            "{brand} order ({awb}). Can we help fix this so you get the delivery?"
        ),
        "ask_reattempt": "When should we try again? Reply with a day (today, tomorrow, or day after) and a slot (morning, afternoon, or evening).",
        "ask_address": "Please share the full address: house number, area, a nearby landmark, and 6-digit pincode.",
        "ask_prepaid": "You can pay online instead of cash at delivery. Reply YES to switch to prepaid, or tell us a reattempt day and slot.",
        "confirm_reattempt": "I can schedule delivery for {date} ({slot}). Reply YES to confirm, or send another day and slot.",
        "confirm_address": "I have noted this address: {line1}, landmark {landmark}, pincode {pincode}. Reply YES to confirm, or send the corrected address.",
        "confirm_prepaid": "I can switch this order to prepaid and send a payment link. Reply YES to confirm.",
        "confirm_rto": "I can mark this order for return. Reply YES to confirm.",
        "resolved_reattempt": "Done. Your delivery is scheduled for {date} ({slot}).",
        "resolved_address": "Done. Your address has been updated for the next delivery attempt.",
        "resolved_prepaid": "Done. Your order is switched to prepaid. You will get a payment link from the delivery team.",
        "resolved_rto": "Understood. I will mark this order for return.",
        "opted_out": "You will not receive further messages from us about this delivery.",
        "closed_polite": "I am sorry for the trouble. If you need help with this delivery, our support team can assist you.",
        "no_promise": "I cannot offer discounts or refunds. I can help schedule a reattempt or return the order. What would you prefer?",
        "redirect": "I can only help with this delivery. Please tell me if you want a reattempt, address update, prepaid payment, or return.",
        "reminder": "Just checking in about your {brand} order ({awb}). If you still want the delivery, please reply with a preferred day and slot.",
        "invalid_pincode": "That pincode does not look serviceable or is incomplete. Please share the correct 6-digit pincode.",
        "ask_day_slot": "Please share the day (today, tomorrow, or day after) and slot (morning, afternoon, or evening).",
        "handed_to_ops": "I have shared this with our support team. They will follow up with you.",
        "write_failed": "I could not confirm this update right now. I have shared it with our support team.",
        "llm_unavailable": "I could not read that right now. Please send your message again in a moment.",
    },
    "hi": {
        "contact": "नमस्ते {name}, मैं Dellivery सपोर्ट से हूँ। आपका {brand} ऑर्डर ({awb}) डिलीवर नहीं हो पाया। क्या हम इसे ठीक करने में मदद करें?",
        "ask_reattempt": "हम दोबारा कब आएँ? कृपया दिन (आज, कल या परसों) और समय (सुबह, दोपहर या शाम) बताइए।",
        "ask_address": "कृपया पूरा पता भेजें: घर नंबर, इलाका, कोई नज़दीकी पहचान, और 6 अंकों का पिनकोड।",
        "ask_prepaid": "आप डिलीवरी पर नकद की जगह ऑनलाइन भुगतान कर सकते हैं। प्रीपेड करने के लिए हाँ लिखें, या नया डिलीवरी समय बताइए।",
        "confirm_reattempt": "मैं डिलीवरी {date} ({slot}) के लिए तय कर सकती/सकता हूँ। पुष्टि के लिए हाँ लिखें, या दूसरा दिन और समय भेजें।",
        "confirm_address": "मैंने यह पता नोट किया है: {line1}, पहचान {landmark}, पिनकोड {pincode}। पुष्टि के लिए हाँ लिखें, या सही पता भेजें।",
        "confirm_prepaid": "मैं इस ऑर्डर को प्रीपेड पर बदल सकती/सकता हूँ। पुष्टि के लिए हाँ लिखें।",
        "confirm_rto": "मैं इस ऑर्डर को वापस भेजने के लिए मार्क कर सकती/सकता हूँ। पुष्टि के लिए हाँ लिखें।",
        "resolved_reattempt": "हो गया। आपकी डिलीवरी {date} ({slot}) के लिए तय कर दी गई है।",
        "resolved_address": "हो गया। अगली डिलीवरी के लिए आपका पता अपडेट कर दिया गया है।",
        "resolved_prepaid": "हो गया। आपका ऑर्डर प्रीपेड कर दिया गया है। भुगतान लिंक आपको डिलीवरी टीम से मिलेगा।",
        "resolved_rto": "ठीक है। मैं इस ऑर्डर को वापस भेजने के लिए मार्क कर रहा/रही हूँ।",
        "opted_out": "इस डिलीवरी के बारे में आपको आगे हमसे कोई संदेश नहीं मिलेगा।",
        "closed_polite": "परेशानी के लिए माफ़ी चाहते हैं। अगर आपको इस डिलीवरी में मदद चाहिए तो हमारी सपोर्ट टीम आपकी सहायता करेगी।",
        "no_promise": "मैं छूट या रिफंड नहीं दे सकती/सकता। मैं डिलीवरी दोबारा तय करने या ऑर्डर वापस करने में मदद कर सकती/सकता हूँ। आप क्या चाहेंगे?",
        "redirect": "मैं सिर्फ इस डिलीवरी में मदद कर सकती/सकता हूँ। कृपया बताइए: दोबारा डिलीवरी, पता बदलना, ऑनलाइन भुगतान या वापस भेजना।",
        "reminder": "आपके {brand} ऑर्डर ({awb}) के बारे में याद दिला रहे हैं। अगर आप डिलीवरी चाहते हैं, तो कृपया दिन और समय बताइए।",
        "invalid_pincode": "यह पिनकोड सही नहीं लग रहा या अधूरा है। कृपया सही 6 अंकों का पिनकोड भेजें।",
        "ask_day_slot": "कृपया दिन (आज, कल या परसों) और समय (सुबह, दोपहर या शाम) बताइए।",
        "handed_to_ops": "मैंने यह हमारी सपोर्ट टीम को भेज दिया है। वे आपसे संपर्क करेंगे।",
        "write_failed": "अभी यह अपडेट कन्फर्म नहीं हो पाया। मैंने इसे हमारी सपोर्ट टीम को भेज दिया है।",
        "llm_unavailable": "अभी मैं आपका संदेश पढ़ नहीं पाया। कृपया थोड़ी देर में फिर भेजें।",
    },
    "ta": {
        "contact": "வணக்கம் {name}, நான் Dellivery ஆதரவிலிருந்து பேசுகிறேன். உங்கள் {brand} ஆர்டர் ({awb}) டெலிவரி செய்ய முடியவில்லை. இதை சரி செய்ய உதவலாமா?",
        "ask_reattempt": "மீண்டும் எப்போது வர வேண்டும்? நாள் (இன்று, நாளை, நாளை மறுநாள்) மற்றும் நேரம் (காலை, மதியம், மாலை) தெரிவிக்கவும்.",
        "ask_address": "முழு முகவரியை அனுப்புங்கள்: வீட்டெண், பகுதி, அருகிலுள்ள அடையாளம், 6 இலக்க பின்கோடு.",
        "ask_prepaid": "டெலிவரியில் பணம் கொடுப்பதற்கு பதில் ஆன்லைனில் செலுத்தலாம். prepaid-ஆக மாற்ற YES என்று பதிலளிக்கவும், அல்லது புதிய நேரத்தை சொல்லுங்கள்.",
        "confirm_reattempt": "டெலிவரியை {date} ({slot})க்கு ஏற்பாடு செய்யலாம். உறுதிப்படுத்த YES என்று பதிலளிக்கவும், அல்லது வேறு நாள்/நேரம் சொல்லுங்கள்.",
        "confirm_address": "இந்த முகவரியை குறித்துள்ளேன்: {line1}, அடையாளம் {landmark}, பின்கோடு {pincode}. உறுதிப்படுத்த YES என்று பதிலளிக்கவும், அல்லது சரியான முகவரியை அனுப்புங்கள்.",
        "confirm_prepaid": "இந்த ஆர்டரை prepaid-ஆக மாற்றலாம். உறுதிப்படுத்த YES என்று பதிலளிக்கவும்.",
        "confirm_rto": "இந்த ஆர்டரை திருப்பி அனுப்ப குறிக்கலாம். உறுதிப்படுத்த YES என்று பதிலளிக்கவும்.",
        "resolved_reattempt": "முடிந்தது. உங்கள் டெலிவரி {date} ({slot})க்கு திட்டமிடப்பட்டது.",
        "resolved_address": "முடிந்தது. அடுத்த டெலிவரிக்காக உங்கள் முகவரி புதுப்பிக்கப்பட்டது.",
        "resolved_prepaid": "முடிந்தது. உங்கள் ஆர்டர் prepaid-ஆக மாற்றப்பட்டது. கட்டண இணைப்பு டெலிவரி குழுவிலிருந்து வரும்.",
        "resolved_rto": "சரி. இந்த ஆர்டரை திருப்பி அனுப்ப குறிக்கிறேன்.",
        "opted_out": "இந்த டெலிவரி குறித்து இனிமேல் உங்களுக்கு எங்கள் செய்தி வராது.",
        "closed_polite": "சிரமத்திற்கு மன்னிக்கவும். இந்த டெலிவரிக்கு உதவி வேண்டுமானால் எங்கள் ஆதரவு குழு உதவும்.",
        "no_promise": "தள்ளுபடி அல்லது பணம் திருப்பி தர முடியாது. மீண்டும் டெலிவரி அல்லது ஆர்டரை திருப்பி அனுப்ப உதவலாம். நீங்கள் என்ன விரும்புகிறீர்கள்?",
        "redirect": "இந்த டெலிவரிக்கு மட்டுமே நான் உதவ முடியும். மீண்டும் டெலிவரி, முகவரி மாற்றம், ஆன்லைன் கட்டணம் அல்லது திருப்பு அனுப்புதல் - எது வேண்டும் என்று சொல்லுங்கள்.",
        "reminder": "உங்கள் {brand} ஆர்டர் ({awb}) குறித்து நினைவூட்டல். டெலிவரி வேண்டுமானால் விருப்பமான நாள் மற்றும் நேரத்தை பதிலளிக்கவும்.",
        "invalid_pincode": "இந்த பின்கோடு சரியாக இல்லை அல்லது முழுமையாக இல்லை. சரியான 6 இலக்க பின்கோடை அனுப்புங்கள்.",
        "ask_day_slot": "நாள் (இன்று, நாளை, நாளை மறுநாள்) மற்றும் நேரம் (காலை, மதியம், மாலை) தெரிவிக்கவும்.",
        "handed_to_ops": "இதை எங்கள் ஆதரவு குழுவிடம் பகிர்ந்துள்ளேன். அவர்கள் உங்களை தொடர்புகொள்வார்கள்.",
        "write_failed": "இப்போது இந்த மாற்றத்தை உறுதிப்படுத்த முடியவில்லை. இதை எங்கள் ஆதரவு குழுவிடம் பகிர்ந்துள்ளேன்.",
        "llm_unavailable": "இப்போது உங்கள் செய்தியை படிக்க முடியவில்லை. சிறிது நேரம் கழித்து மீண்டும் அனுப்புங்கள்.",
    },
}

SUPPORTED = {"en", "hi", "ta"}

def resolve_locale(*, customer_text: str | None = None, preferred_language: str | None = None, detected: str | None = None) -> str:
    if detected in SUPPORTED:
        return detected
    if detected == "hinglish":
        return "en"
    if customer_text:
        if any("\u0B80" <= char <= "\u0BFF" for char in customer_text):
            return "ta"
        if any("\u0900" <= char <= "\u097F" for char in customer_text):
            return "hi"
    if preferred_language in SUPPORTED:
        return preferred_language
    return "en"

def format_slot(locale: str, slot: str) -> str:
    labels = LABELS.get(locale, LABELS["en"])
    return labels.get(slot, slot)

def render(locale: str, key: str, **values: Any) -> str:
    messages = MESSAGES.get(locale, MESSAGES["en"])
    template = messages.get(key) or MESSAGES["en"][key]
    text = template
    for name, value in values.items():
        if name == "slot" and locale in LABELS:
            value = format_slot(locale, str(value))
        text = text.replace("{" + name + "}", str(value))
    return text
