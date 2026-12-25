"""The only words the AI may see. Every other word a customer types is sent as "[hidden]".

A list of names to hide can never be complete. A list of allowed words can: a name or a place is not on it.
Never add a word that is also a name or a part of an address (rose, garden, road, temple, sector).
"""

from app.language import ENGLISH_WORDS, HINGLISH_WORDS, normalize

_ENGLISH = """
a able about accept accepted again all already also always am an and angry any anymore anyone anything are aren't as ask asked at
available away back bad be because been before being better between bot both box bring brother busy but buy by call called
calling came can can't cancel cannot card cash change check cheap cheated collect come coming complaint confused contact cost could
courier customer damaged date daughter day days delay delayed deliver delivered delivery did didn't different do does doesn't don't done
dont early else email enough even ever every expensive explain family father few find first for forget forgot from get getting
give given go going gone got had happen happened has have haven't he hello help her here him his home hope hours how i i'd i'll
i'm i've if in instead interested is isn't it it's item just keep know last late later leave leaving less let like little
long longer lost made make many matter may maybe me mean message messages mistake money month more mother much must my name need needed
neighbour neighbor never new next night no nobody none not nothing now number of off office ok okay old on once one online only open
or order ordered other our out outside over own package paid parcel pay paying payment person phone pick please possible
problem product quality question reach ready really reason receive received refuse refund reply return right same say saying see
seller send sent she should sick since sir sister size slow some someone something soon sorry still stop sure take taken talk
tell than that that's the their them then there these they thing think this those time to today told tomorrow too town travel
travelling tried trust try two understand until up update upset urgent us use very wait waiting want wanted was wasn't way we week
well went were what when where which who why wife will with without won't work working worried would wrong year yes yesterday yet you your
discount free price link upi otp scam fake husband son
"""
_ROMAN_HINDI = """
aana aane aaye aaya aayega aayi abhi acha achha accha agar aise aur baad baar baat baje bahar bahut bas bata batana bataiye beta bheja
bhejenge bhi bhool biwi bolo bol chahie chhutti chuka deliver dekh dekho dekhna der dete deta di din diya do dobara dost ek gaye ghante
haal hafte hamara hamare hogi hoga ho hone humein hum iska isko itna jab jaise jald jaldi jao jaldi jayega kaam kaise kaisa kam
karke karta karte karu khud kisi kitna kitne koi kuch kyunki lagta lekin le liya mahina mana mangwaya mat milega mila mile milna
mujhko nahi naam office paise pati phone phir problem pura raho rakh rakho ruko saath sab saman samajh samay se shayad si sirf
soch socha sochunga subah tak tab talk time to un unko usko wahi waqt woh wo ye yeh yahan wahan
"""
_HINDI = """
अगर अच्छा अब अभी आ आऊंगा आएगा आज आना आप आपका आपको आया इस इसे उस उसे एक ऐसे और कब कम कर करना करूं करेंगे करो कल का काम कि किसी की कुछ के कैसे
को कोई कौन क्या क्यों क्योंकि खराब गया गई घर चाहता चाहते चाहिए छुट्टी जब जल्दी जा जाना जी जो ठीक डिलीवरी तक तब तो था थी थे दिन दिया दे देना देर दो दोबारा
नहीं ना नाम ने पति पत्नी पर परसों पहले पार्सल पैसा पैसे फिर फोन बंद बहुत बात बाद बाहर बेटा भाई भी भेज भेजना भेजो मत मदद मन मां मिल मिला मिलेगा मुझे में मेरा मेरी
मेरे मैं मैंने यह यहां या ये रहा रही रहे रुको लगता ले लेकिन लेना वह वहां वाला वापस वो शाम शायद समझ समय सर सही सामान सिर्फ से सोच हम हमारा हमें हां हाँ ही हुआ है हैं
हो होगा होगी हूं हूँ ऑर्डर ऑफिस ऑनलाइन
"""
_TAMIL = """
அது அதை அப்பா அப்புறம் அம்மா அவர் அல்ல அனுப்ப ஆம் ஆர்டர் ஆனால் இங்கே இது இதை இந்த இப்போ இப்போது இல்ல இல்லை இன்று இன்னும் உங்கள் உதவி ஊரில் எங்கே எதுவும்
எந்த எப்படி எப்போ எப்போது எல்லாம் என் என்ன என்னால் எனக்கு ஏன் ஒரு ஒன்றும் கணவர் கால் காலை கொஞ்சம் கொடு சரி சொல்லுங்கள் தம்பி தயவுசெய்து தான் தெரியவில்லை தெரியாது
நாங்கள் நாள் நாளை நான் நீங்கள் நேரம் பணம் பதில் பார்சல் பிறகு பிரச்சனை புரியவில்லை பெயர் பேச போன் மட்டும் மறுபடியும் மாலை முடியாது முடியுமா மனைவி யார் யோசிக்க
வந்து வர வரும் வாங்க வீட்டில் வெளியே வேண்டும் வேண்டாம் வேலை டெலிவரி
"""
_ROMAN_TAMIL = """
adhu ama aana anupunga appa amma apparam enna ennala enaku enakku epdi epo eppo ille illa illai inga inniku indha
ippo konjam mudiyadhu mudiyuma naan naalaiku neenga nga panam parcel sari sollunga theriyala theriyadhu thambi veliya venum
vendam varum vaanga velai
"""
# In the shared language lists, but they are names or parts of an address.
_NOT_SAFE = {"jeeta", "house", "near", "gali", "makan"}

SAFE_WORDS = frozenset(
    normalize(" ".join((_ENGLISH, _ROMAN_HINDI, _HINDI, _TAMIL, _ROMAN_TAMIL))).split()
) | {normalize(word) for word in ENGLISH_WORDS | HINGLISH_WORDS} - _NOT_SAFE
