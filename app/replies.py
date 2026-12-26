"""Every message we can send, in 4 languages. Fixed text only: we never promise money back or a lower price.

`{...}` parts are filled in by app/agent.py. Order of languages: en, hinglish, hi, ta.
"""

LANGUAGES = ("en", "hinglish", "hi", "ta")

_TEMPLATES = {
    # ---------- opening messages, by reason_code ----------
    "open_not_reachable": (
        "Hi! We tried to deliver your {brand} parcel but could not reach you. Which day and time suits you: morning, afternoon or evening? Reply STOP to stop messages.",
        "Namaste! Hum aapka {brand} parcel dene aaye the, par aapse baat nahi ho payi. Kaunsa din aur time theek rahega: subah, dopahar ya shaam? Messages band karne ke liye STOP likhein.",
        "नमस्ते! हम आपका {brand} पार्सल देने आए थे, पर आपसे बात नहीं हो पाई। कौन सा दिन और समय ठीक रहेगा: सुबह, दोपहर या शाम? मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம்! உங்கள் {brand} பார்சலை டெலிவரி செய்ய வந்தோம், ஆனால் உங்களை தொடர்பு கொள்ள முடியவில்லை. எந்த நாள், எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை? மெசேஜ்களை நிறுத்த STOP என அனுப்புங்கள்."),
    "open_future": (
        "Hi! You asked us to deliver your {brand} parcel later. Which day and time suits you: morning, afternoon or evening? Reply STOP to stop messages.",
        "Namaste! Aapne {brand} parcel baad mein mangwaya tha. Kaunsa din aur time theek rahega: subah, dopahar ya shaam? Messages band karne ke liye STOP likhein.",
        "नमस्ते! आपने {brand} पार्सल बाद में मंगवाया था। कौन सा दिन और समय ठीक रहेगा: सुबह, दोपहर या शाम? मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம்! {brand} பார்சலை பிறகு டெலிவரி செய்யச் சொன்னீர்கள். எந்த நாள், எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை? மெசேஜ்களை நிறுத்த STOP என அனுப்புங்கள்."),
    "open_address": (
        "Hi! We could not find the address for your {brand} parcel. Please send your house number and street, a landmark and the 6-digit pincode. Reply STOP to stop messages.",
        "Namaste! Aapke {brand} parcel ka address nahi mila. Ghar ka number aur street, landmark aur 6 digit ka pincode bhejiye. Messages band karne ke liye STOP likhein.",
        "नमस्ते! आपके {brand} पार्सल का पता नहीं मिला। मकान नंबर और गली, लैंडमार्क और 6 अंकों का पिनकोड भेजिए। मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம்! உங்கள் {brand} பார்சலுக்கான முகவரி கிடைக்கவில்லை. வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம், 6 இலக்க பின்கோடு ஆகியவற்றை அனுப்புங்கள். மெசேஜ்களை நிறுத்த STOP என அனுப்புங்கள்."),
    "open_cod": (
        "Hi! Cash was not ready for your {brand} parcel. Would you like to pay online instead, or pick another day for delivery? Reply STOP to stop messages.",
        "Namaste! Aapke {brand} parcel ke liye cash ready nahi tha. Kya aap online pay karna chahenge, ya delivery ke liye koi aur din chunenge? Messages band karne ke liye STOP likhein.",
        "नमस्ते! आपके {brand} पार्सल के लिए नकद तैयार नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे, या डिलीवरी के लिए कोई और दिन चुनेंगे? मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம்! உங்கள் {brand} பார்சலுக்கு பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த விரும்புகிறீர்களா, அல்லது வேறு நாளில் டெலிவரி வேண்டுமா? மெசேஜ்களை நிறுத்த STOP என அனுப்புங்கள்."),
    "open_refused": (
        "Hi! Your {brand} parcel was not accepted. Should we deliver it again on another day, or return it to the seller? Reply STOP to stop messages.",
        "Namaste! Aapka {brand} parcel liya nahi gaya. Kya hum ise kisi aur din dobara bhejein, ya seller ko wapas kar dein? Messages band karne ke liye STOP likhein.",
        "नमस्ते! आपका {brand} पार्सल लिया नहीं गया। क्या हम इसे किसी और दिन दोबारा भेजें, या विक्रेता को वापस कर दें? मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம்! உங்கள் {brand} பார்சல் பெறப்படவில்லை. வேறு நாளில் மீண்டும் கொண்டு வரலாமா, அல்லது விற்பனையாளருக்கு திருப்பி அனுப்பலாமா? மெசேஜ்களை நிறுத்த STOP என அனுப்புங்கள்."),
    # ---------- slot ----------
    "ask_day_slot": (
        "Which day should we deliver, and at what time: morning, afternoon or evening?",
        "Kis din deliver karein, aur kis time: subah, dopahar ya shaam?",
        "किस दिन डिलीवर करें, और किस समय: सुबह, दोपहर या शाम?",
        "எந்த நாளில் டெலிவரி செய்யலாம், எந்த நேரத்தில்: காலை, மதியம் அல்லது மாலை?"),
    "ask_day": (
        "Which day should we deliver? You can choose {days}.",
        "Kis din deliver karein? Aap {days} chun sakte hain.",
        "किस दिन डिलीवर करें? आप {days} चुन सकते हैं।",
        "எந்த நாளில் டெலிவரி செய்யலாம்? {days} தேர்வு செய்யலாம்."),
    "ask_slot": (
        "What time on {day} suits you: morning, afternoon or evening?",
        "{day} ko kaunsa time theek rahega: subah, dopahar ya shaam?",
        "{day} को कौन सा समय ठीक रहेगा: सुबह, दोपहर या शाम?",
        "{day} அன்று எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?"),
    "bad_day": (
        "Sorry, we cannot deliver then. The nearest days are {days}. Which one suits you?",
        "Maaf kijiye, us samay delivery nahi ho sakti. Sabse paas ke din hain: {days}. Kaunsa din theek rahega?",
        "माफ़ कीजिए, उस समय डिलीवरी नहीं हो सकती। सबसे पास के दिन हैं: {days}। कौन सा दिन ठीक रहेगा?",
        "மன்னிக்கவும், அப்போது டெலிவரி செய்ய முடியாது. அருகிலுள்ள நாட்கள்: {days}. எது வசதி?"),
    "confirm_reattempt": (
        "We will deliver on {day}, in the {slot}. Is that correct? Reply YES to confirm.",
        "Hum {day} ko {slot} mein deliver karenge. Kya yeh sahi hai? Confirm karne ke liye HAAN likhein.",
        "हम {day} को {slot} में डिलीवर करेंगे। क्या यह सही है? पक्का करने के लिए हाँ लिखें।",
        "{day} அன்று {slot} டெலிவரி செய்வோம். இது சரியா? உறுதி செய்ய ஆம் என அனுப்புங்கள்."),
    "done_reattempt": (
        "Done! Your delivery is booked for {day}, in the {slot}.",
        "Ho gaya! Aapki delivery {day} ko {slot} ke liye book ho gayi hai.",
        "हो गया! आपकी डिलीवरी {day} को {slot} के लिए बुक हो गई है।",
        "முடிந்தது! உங்கள் டெலிவரி {day} அன்று {slot} பதிவு செய்யப்பட்டது."),
    # ---------- address ----------
    "ask_line1": (
        "Please send your house or flat number and the street name.",
        "Apna ghar ya flat number aur street ka naam bhejiye.",
        "अपना मकान या फ्लैट नंबर और गली का नाम भेजिए।",
        "உங்கள் வீட்டு எண் மற்றும் தெரு பெயரை அனுப்புங்கள்."),
    "ask_landmark": (
        "Please send a landmark near your house.",
        "Apne ghar ke paas ka koi landmark bhejiye.",
        "अपने घर के पास का कोई लैंडमार्क भेजिए।",
        "உங்கள் வீட்டின் அருகிலுள்ள ஒரு அடையாளத்தை அனுப்புங்கள்."),
    "ask_pincode": (
        "Please send your 6-digit pincode.",
        "Apna 6 digit ka pincode bhejiye.",
        "अपना 6 अंकों का पिनकोड भेजिए।",
        "உங்கள் 6 இலக்க பின்கோடை அனுப்புங்கள்."),
    "bad_line1": (
        "Sorry, I cannot use that as an address. Please send only your house or flat number and the street name.",
        "Maaf kijiye, main ise address mein nahi likh sakta. Sirf ghar ya flat number aur street ka naam bhejiye.",
        "माफ़ कीजिए, मैं इसे पते में नहीं लिख सकता। सिर्फ़ मकान या फ्लैट नंबर और गली का नाम भेजिए।",
        "மன்னிக்கவும், இதை முகவரியாக எழுத முடியாது. வீட்டு எண் மற்றும் தெரு பெயரை மட்டும் அனுப்புங்கள்."),
    "bad_landmark": (
        "Sorry, I cannot use that as a landmark. Please send a place near your house, like a shop or a temple.",
        "Maaf kijiye, main ise landmark nahi likh sakta. Ghar ke paas ki koi jagah bhejiye, jaise dukaan ya mandir.",
        "माफ़ कीजिए, मैं इसे लैंडमार्क नहीं लिख सकता। घर के पास की कोई जगह भेजिए, जैसे दुकान या मंदिर।",
        "மன்னிக்கவும், இதை அடையாளமாக எழுத முடியாது. வீட்டின் அருகிலுள்ள கடை அல்லது கோவில் போன்ற ஒரு இடத்தை அனுப்புங்கள்."),
    "bad_pincode": (
        "That pincode does not look right. Please send the 6-digit pincode again.",
        "Yeh pincode sahi nahi lag raha. 6 digit ka pincode dobara bhejiye.",
        "यह पिनकोड सही नहीं लग रहा। 6 अंकों का पिनकोड दोबारा भेजिए।",
        "இந்த பின்கோடு சரியாக இல்லை. 6 இலக்க பின்கோடை மீண்டும் அனுப்புங்கள்."),
    "pincode_not_served": (
        "Sorry, we do not deliver to that pincode. Please check it and send the 6-digit pincode again.",
        "Maaf kijiye, is pincode par hamari delivery nahi hai. Check karke 6 digit ka pincode dobara bhejiye.",
        "माफ़ कीजिए, इस पिनकोड पर हमारी डिलीवरी नहीं है। जाँच कर 6 अंकों का पिनकोड दोबारा भेजिए।",
        "மன்னிக்கவும், இந்த பின்கோடுக்கு டெலிவரி இல்லை. சரிபார்த்து 6 இலக்க பின்கோடை மீண்டும் அனுப்புங்கள்."),
    "confirm_address": (
        "New address: {line1}. Landmark: {landmark}. Pincode: {pincode}. Is that correct? Reply YES to confirm.",
        "Naya address: {line1}. Landmark: {landmark}. Pincode: {pincode}. Kya yeh sahi hai? Confirm karne ke liye HAAN likhein.",
        "नया पता: {line1}। लैंडमार्क: {landmark}। पिनकोड: {pincode}। क्या यह सही है? पक्का करने के लिए हाँ लिखें।",
        "புதிய முகவரி: {line1}. அடையாளம்: {landmark}. பின்கோடு: {pincode}. இது சரியா? உறுதி செய்ய ஆம் என அனுப்புங்கள்."),
    "done_address": (
        "Done! Your address is updated. Which day should we deliver, and at what time: morning, afternoon or evening?",
        "Ho gaya! Aapka address update ho gaya hai. Kis din deliver karein, aur kis time: subah, dopahar ya shaam?",
        "हो गया! आपका पता बदल दिया गया है। किस दिन डिलीवर करें, और किस समय: सुबह, दोपहर या शाम?",
        "முடிந்தது! உங்கள் முகவரி மாற்றப்பட்டது. எந்த நாளில் டெலிவரி செய்யலாம், எந்த நேரத்தில்: காலை, மதியம் அல்லது மாலை?"),
    # ---------- prepaid and return ----------
    "confirm_prepaid": (
        "Should we change this order to online payment? You will get a payment link. Reply YES to confirm.",
        "Kya hum is order ko online payment mein badal dein? Aapko payment link milega. Confirm karne ke liye HAAN likhein.",
        "क्या हम इस ऑर्डर को ऑनलाइन भुगतान में बदल दें? आपको पेमेंट लिंक मिलेगा। पक्का करने के लिए हाँ लिखें।",
        "இந்த ஆர்டரை ஆன்லைன் கட்டணமாக மாற்றலாமா? உங்களுக்கு பேமெண்ட் லிங்க் வரும். உறுதி செய்ய ஆம் என அனுப்புங்கள்."),
    "done_prepaid": (
        "Done! Your order is changed to online payment, and the payment link is on its way. To choose a delivery day, just tell us the day and time.",
        "Ho gaya! Aapka order online payment mein badal gaya hai, aur payment link bheja ja raha hai. Delivery ka din chunna ho to din aur time bata dein.",
        "हो गया! आपका ऑर्डर ऑनलाइन भुगतान में बदल गया है, और पेमेंट लिंक भेजा जा रहा है। डिलीवरी का दिन चुनना हो तो दिन और समय बता दें।",
        "முடிந்தது! உங்கள் ஆர்டர் ஆன்லைன் கட்டணமாக மாற்றப்பட்டது, பேமெண்ட் லிங்க் அனுப்பப்படுகிறது. டெலிவரி நாளைத் தேர்வு செய்ய நாளையும் நேரத்தையும் சொல்லுங்கள்."),
    "confirm_rto": (
        "Should we cancel this delivery and return the parcel to the seller? Reply YES to confirm.",
        "Kya hum yeh delivery cancel karke parcel seller ko wapas bhej dein? Confirm karne ke liye HAAN likhein.",
        "क्या हम यह डिलीवरी रद्द करके पार्सल विक्रेता को वापस भेज दें? पक्का करने के लिए हाँ लिखें।",
        "இந்த டெலிவரியை ரத்து செய்து பார்சலை விற்பனையாளருக்கு திருப்பி அனுப்பலாமா? உறுதி செய்ய ஆம் என அனுப்புங்கள்."),
    "done_rto": (
        "Done! The delivery is cancelled and the parcel will go back to the seller.",
        "Ho gaya! Delivery cancel ho gayi hai aur parcel seller ko wapas jayega.",
        "हो गया! डिलीवरी रद्द हो गई है और पार्सल विक्रेता को वापस जाएगा।",
        "முடிந்தது! டெலிவரி ரத்து செய்யப்பட்டது, பார்சல் விற்பனையாளருக்கு திரும்பிச் செல்லும்."),
    # ---------- everything else ----------
    "refuse_discount": (
        "Sorry, we cannot offer discounts or refunds. We can deliver the parcel again on another day, or return it to the seller. Which would you like?",
        "Maaf kijiye, hum discount ya refund nahi de sakte. Hum parcel kisi aur din dobara bhej sakte hain, ya seller ko wapas kar sakte hain. Aap kya chahenge?",
        "माफ़ कीजिए, हम छूट या रिफंड नहीं दे सकते। हम पार्सल किसी और दिन दोबारा भेज सकते हैं, या विक्रेता को वापस कर सकते हैं। आप क्या चाहेंगे?",
        "மன்னிக்கவும், எங்களால் தள்ளுபடி அல்லது பணம் திரும்ப வழங்க முடியாது. பார்சலை வேறு நாளில் மீண்டும் கொண்டு வரலாம், அல்லது விற்பனையாளருக்கு திருப்பி அனுப்பலாம். எது வேண்டும்?"),
    "refuse_discount_short": (
        "Sorry, we cannot offer discounts or refunds.",
        "Maaf kijiye, hum discount ya refund nahi de sakte.",
        "माफ़ कीजिए, हम छूट या रिफंड नहीं दे सकते।",
        "மன்னிக்கவும், எங்களால் தள்ளுபடி அல்லது பணம் திரும்ப வழங்க முடியாது."),
    "close_politely": (
        "Sorry for the trouble. We will not take more of your time now. If you need help with this delivery, just write to us here.",
        "Takleef ke liye maaf kijiye. Hum abhi aapka aur samay nahi lenge. Is delivery mein madad chahiye ho to yahin likh dein.",
        "तकलीफ़ के लिए माफ़ कीजिए। हम अभी आपका और समय नहीं लेंगे। इस डिलीवरी में मदद चाहिए हो तो यहीं लिख दें।",
        "சிரமத்திற்கு மன்னிக்கவும். இப்போது உங்கள் நேரத்தை மேலும் எடுக்க மாட்டோம். இந்த டெலிவரிக்கு உதவி வேண்டுமென்றால் இங்கே எழுதுங்கள்."),
    "off_topic": (
        "Sorry, I can only help with this delivery.",
        "Maaf kijiye, main sirf is delivery mein madad kar sakta hoon.",
        "माफ़ कीजिए, मैं सिर्फ़ इस डिलीवरी में मदद कर सकता हूँ।",
        "மன்னிக்கவும், இந்த டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்."),
    "who_we_are": (
        "This is the automated delivery assistant of Dellivery, the courier for your {brand} parcel. We only help with this delivery, and we never ask for your OTP, card number or password here.",
        "Main Dellivery ka automated delivery assistant hoon, jo aapka {brand} parcel deliver kar rahi hai. Hum sirf is delivery mein madad karte hain, aur yahan kabhi OTP, card number ya password nahi maangte.",
        "मैं Dellivery का ऑटोमेटेड डिलीवरी असिस्टेंट हूँ, जो आपका {brand} पार्सल डिलीवर कर रही है। हम सिर्फ़ इस डिलीवरी में मदद करते हैं, और यहाँ कभी OTP, कार्ड नंबर या पासवर्ड नहीं माँगते।",
        "இது உங்கள் {brand} பார்சலை டெலிவரி செய்யும் Dellivery நிறுவனத்தின் தானியங்கி உதவியாளர். இந்த டெலிவரிக்கு மட்டுமே உதவுகிறோம். OTP, கார்டு எண் அல்லது பாஸ்வேர்டை இங்கே ஒருபோதும் கேட்க மாட்டோம்."),
    "received": (
        "Thank you for telling us. Our records still show this parcel as not delivered, so I have asked our team to check. Nothing has been changed.",
        "Batane ke liye dhanyavaad. Hamare record mein yeh parcel abhi deliver nahi hua hai, isliye maine hamari team ko check karne ko kaha hai. Kuch badla nahi gaya hai.",
        "बताने के लिए धन्यवाद। हमारे रिकॉर्ड में यह पार्सल अभी डिलीवर नहीं हुआ है, इसलिए मैंने हमारी टीम को जाँचने को कहा है। कुछ बदला नहीं गया है।",
        "தெரிவித்ததற்கு நன்றி. எங்கள் பதிவில் இந்த பார்சல் இன்னும் டெலிவரி ஆகவில்லை, எனவே சரிபார்க்க எங்கள் குழுவிடம் சொல்லியுள்ளேன். எதுவும் மாற்றப்படவில்லை."),
    "wait": (
        "No problem, take your time. Message us here when you are ready.",
        "Koi baat nahi, aap aaram se sochiye. Jab aap taiyaar hon, yahan message kar dijiye.",
        "कोई बात नहीं, आप आराम से सोचिए। जब आप तैयार हों, यहाँ मैसेज कर दीजिए।",
        "பரவாயில்லை, நிதானமாக யோசியுங்கள். நீங்கள் தயாரானதும் இங்கே மெசேஜ் செய்யுங்கள்."),
    "clarify": (
        "Sorry, I did not understand that.",
        "Maaf kijiye, main samajh nahi paya.",
        "माफ़ कीजिए, मैं समझ नहीं पाया।",
        "மன்னிக்கவும், எனக்குப் புரியவில்லை."),
    "ask_cod": (
        "Would you like to pay online, or pick another day for delivery?",
        "Kya aap online pay karna chahenge, ya delivery ke liye koi aur din chunenge?",
        "क्या आप ऑनलाइन भुगतान करना चाहेंगे, या डिलीवरी के लिए कोई और दिन चुनेंगे?",
        "ஆன்லைனில் செலுத்த விரும்புகிறீர்களா, அல்லது வேறு நாளில் டெலிவரி வேண்டுமா?"),
    "ask_refused": (
        "Should we deliver the parcel again on another day, or return it to the seller?",
        "Kya hum parcel kisi aur din dobara bhejein, ya seller ko wapas kar dein?",
        "क्या हम पार्सल किसी और दिन दोबारा भेजें, या विक्रेता को वापस कर दें?",
        "பார்சலை வேறு நாளில் மீண்டும் கொண்டு வரலாமா, அல்லது விற்பனையாளருக்கு திருப்பி அனுப்பலாமா?"),
    "ask_change": (
        "No problem, nothing is changed. What should be different?",
        "Koi baat nahi, kuch badla nahi gaya hai. Kya alag hona chahiye?",
        "कोई बात नहीं, कुछ बदला नहीं गया है। क्या अलग होना चाहिए?",
        "பரவாயில்லை, எதுவும் மாற்றப்படவில்லை. என்ன மாற்ற வேண்டும்?"),
    "already_done": (
        "Your last request is already saved. If you want to choose or change the delivery day, just tell us the day and time.",
        "Aapki pichhli request save ho chuki hai. Delivery ka din chunna ya badalna ho to din aur time bata dein.",
        "आपका पिछला अनुरोध सेव हो चुका है। डिलीवरी का दिन चुनना या बदलना हो तो दिन और समय बता दें।",
        "உங்கள் முந்தைய கோரிக்கை ஏற்கனவே சேமிக்கப்பட்டது. டெலிவரி நாளைத் தேர்வு செய்ய அல்லது மாற்ற, நாளையும் நேரத்தையும் சொல்லுங்கள்."),
    "reminder": (
        "Hi! A small reminder about your {brand} parcel: we are still waiting for your reply. Please answer here so we can help. Reply STOP to stop messages.",
        "Namaste! Aapke {brand} parcel ke baare mein yaad dila rahe hain: hum aapke jawab ka intezaar kar rahe hain. Kripya yahan reply karein. Messages band karne ke liye STOP likhein.",
        "नमस्ते! आपके {brand} पार्सल के बारे में याद दिला रहे हैं: हम आपके जवाब का इंतज़ार कर रहे हैं। कृपया यहाँ जवाब दें। मैसेज बंद करने के लिए STOP लिखें।",
        "வணக்கம்! உங்கள் {brand} பார்சல் பற்றிய நினைவூட்டல்: உங்கள் பதிலுக்காக காத்திருக்கிறோம். தயவுசெய்து இங்கே பதில் அனுப்புங்கள். மெசேஜ்களை நிறுத்த STOP என அனுப்புங்கள்."),
    "to_desk": (
        "Sorry, I am not able to sort this out here. I have asked our team to look at your delivery.",
        "Maaf kijiye, main yahan ise theek nahi kar pa raha. Maine hamari team ko aapki delivery dekhne ko kaha hai.",
        "माफ़ कीजिए, मैं यहाँ इसे ठीक नहीं कर पा रहा। मैंने हमारी टीम को आपकी डिलीवरी देखने को कहा है।",
        "மன்னிக்கவும், இதை என்னால் இங்கே சரிசெய்ய முடியவில்லை. உங்கள் டெலிவரியைப் பார்க்க எங்கள் குழுவிடம் சொல்லியுள்ளேன்."),
    "write_failed": (
        "Sorry, our system could not confirm this change yet. I have asked our team to check it.",
        "Maaf kijiye, hamara system abhi is badlav ko confirm nahi kar paya. Maine hamari team ko check karne ko kaha hai.",
        "माफ़ कीजिए, हमारा सिस्टम अभी इस बदलाव की पुष्टि नहीं कर पाया। मैंने हमारी टीम को जाँचने को कहा है।",
        "மன்னிக்கவும், எங்கள் சிஸ்டம் இந்த மாற்றத்தை இன்னும் உறுதி செய்யவில்லை. சரிபார்க்க எங்கள் குழுவிடம் சொல்லியுள்ளேன்."),
    # ---------- demo chat limits (shown under the chat, not saved as messages) ----------
    "limit_chat": (
        "Thank you for trying the demo! This chat has reached its message limit. Please start a new demo chat. You can still send STOP.",
        "Demo try karne ke liye dhanyavaad! Is chat ki message limit poori ho gayi hai. Kripya naya demo chat shuru karein. Aap STOP ab bhi bhej sakte hain.",
        "डेमो आज़माने के लिए धन्यवाद! इस चैट की मैसेज सीमा पूरी हो गई है। कृपया नई डेमो चैट शुरू करें। आप STOP अब भी भेज सकते हैं।",
        "டெமோவை முயற்சித்ததற்கு நன்றி! இந்த சாட்டின் மெசேஜ் வரம்பு முடிந்தது. புதிய டெமோ சாட்டைத் தொடங்குங்கள். STOP என இப்போதும் அனுப்பலாம்."),
    "limit_visitor": (
        "Thank you for trying the demo! You have sent many messages this hour. Please try again a little later. You can still send STOP.",
        "Demo try karne ke liye dhanyavaad! Aapne is ghante mein kaafi messages bheje hain. Kripya thodi der baad koshish karein. Aap STOP ab bhi bhej sakte hain.",
        "डेमो आज़माने के लिए धन्यवाद! आपने इस घंटे में काफ़ी मैसेज भेजे हैं। कृपया थोड़ी देर बाद कोशिश करें। आप STOP अब भी भेज सकते हैं।",
        "டெமோவை முயற்சித்ததற்கு நன்றி! இந்த ஒரு மணி நேரத்தில் நிறைய மெசேஜ்கள் அனுப்பியுள்ளீர்கள். சிறிது நேரம் கழித்து முயற்சிக்கவும். STOP என இப்போதும் அனுப்பலாம்."),
    "confirm_opt_out": (
        "Do you want us to stop sending you messages? Reply YES to stop them.",
        "Kya aap chahte hain ki hum aapko messages bhejna band kar dein? Band karne ke liye HAAN likhein.",
        "क्या आप चाहते हैं कि हम आपको मैसेज भेजना बंद कर दें? बंद करने के लिए हाँ लिखें।",
        "உங்களுக்கு மெசேஜ் அனுப்புவதை நிறுத்த வேண்டுமா? நிறுத்த ஆம் என அனுப்புங்கள்."),
    "opted_out": (
        "You will not get any more messages from us.",
        "Ab aapko hamari taraf se koi message nahi aayega.",
        "अब आपको हमारी तरफ़ से कोई मैसेज नहीं आएगा।",
        "இனி எங்களிடமிருந்து உங்களுக்கு மெசேஜ் வராது."),
}

SLOT_NAMES = {
    "morning": ("morning", "subah", "सुबह", "காலை"),
    "afternoon": ("afternoon", "dopahar", "दोपहर", "மதியம்"),
    "evening": ("evening", "shaam", "शाम", "மாலை"),
}
_DAY_NAMES = (
    ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    ("Somvar", "Mangalvar", "Budhvar", "Guruvar", "Shukravar", "Shanivar", "Ravivar"),
    ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"),
    ("திங்கட்கிழமை", "செவ்வாய்க்கிழமை", "புதன்கிழமை", "வியாழக்கிழமை", "வெள்ளிக்கிழமை", "சனிக்கிழமை", "ஞாயிற்றுக்கிழமை"),
)
_ENGLISH_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_MONTH_NAMES = (
    _ENGLISH_MONTHS, _ENGLISH_MONTHS,
    ("जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"),
    ("ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"),
)
_OR = ("or", "ya", "या", "அல்லது")


def day_name(day, language):
    """A date as text, like "Wednesday 30 Dec"."""
    index = LANGUAGES.index(language)
    return f"{_DAY_NAMES[index][day.weekday()]} {day.day} {_MONTH_NAMES[index][day.month - 1]}"


def day_list(days, language):
    return f" {_OR[LANGUAGES.index(language)]} ".join(day_name(day, language) for day in days)


def slot_name(slot, language):
    return SLOT_NAMES[slot][LANGUAGES.index(language)]


def render(name, language, **values):
    """Fill one template in one language."""
    text = _TEMPLATES[name][LANGUAGES.index(language)].format(**values)
    return " ".join(text.split())  # removes the double space when the brand is missing
