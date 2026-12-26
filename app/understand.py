"""Turn one customer message into one intent, using our own rules (no AI).

Order: STOP -> full address -> already received -> return -> discount -> prepaid -> address -> needs time -> slot -> soft "don't want"
-> who are you -> abuse -> off-topic -> yes / no -> unsure.
Abuse comes after every request, so "useless service, return it" is handled as a return.
"""

import re
from dataclasses import dataclass, field

from app.address import AddressParts, looks_like_address, read_address
from app.language import has_word, normalize, tokens, word_pattern
from app.slots import SlotRequest, read_slot

# ---------- STOP ----------
BARE_STOP = re.compile(r"^(?:please )?(?:stop|unsubscribe|opt ?out|स्टॉप|ஸ்டாப்)(?: (?:stop|it|now|please|pls))*$")
_EN_FILL = r"(?:(?:send|sending|me|us|any|these|the|your|more|ever|again|this|such|with|all|to) )*"
_EN_MESSAGE = r"(?:messag\w*|msg\w*|text(?:s|ing| me)?|sms\w*|whatsapp\w*|spam\w*|contact(?:ing)?|notif\w*)"
_HI_MESSAGE = r"(?:message|messages|msg|msgs|sms|whatsapp|bhejna)"
STOP_MESSAGES = (
    rf"(?<!don't )(?<!do not )(?:stop|don't|dont|do not|never|quit|no more) {_EN_FILL}{_EN_MESSAGE}",
    r"stop sending(?: me)?", r"remove my (?:phone |mobile )?number", r"take me off", r"unsubscribe(?: me)?", r"opt me out",
    rf"{_HI_MESSAGE} (?:(?:karna|bhejna|karne|mujhe|ye|yeh) )*(?:band|bandh|mat|na|nahin?)(?= (?:kar|bhej|chahiye|do)|$)[a-z ]*",
    rf"(?:message|msg|sms) (?:enakku |ini )?(?:anuppa(?:dh?|th?)\w*|anuppa venda+m?|panna(?:dh?|th?)\w*|venda+m?)",
    rf"mat (?:bhejo|karo) {_HI_MESSAGE}", rf"band karo {_HI_MESSAGE}",
    r"(?:मैसेज|मेसेज|संदेश|एसएमएस|भेजना)(?: (?:भेजना|करना|मुझे|भेजने))* (?:बंद|मत|न|ना|नहीं चाहिए)", r"मत (?:भेजो|करो) (?:मैसेज|मेसेज)",
    r"(?:மெசேஜ்|மெசேஜ|மேசேஜ்|செய்தி|குறுஞ்செய்தி)[^ ]*(?: (?:எனக்கு|இனி))* (?:அனுப்பாதீ|அனுப்பாதே|அனுப்ப வேண்டாம்|அனுப்புவதை நிறுத்து|பண்ணாதீ|பண்ண வேண்டாம்|வேண்டாம்|நிறுத்து)",
)

# ---------- return ----------
_EN_NOT = r"(?:don't|dont|do not|never|not|no need to)(?: (?:you|please|want|to|need|have|just))*"
# "don't return it", "cancel mat karo": the customer wants the parcel. Removed before looking for a return.
KEEP_PARCEL = (
    rf"{_EN_NOT} (?:cancel|return|send (?:it )?back|take (?:it )?back)(?:ing)?(?: (?:it|this|the (?:order|parcel)))?",
    r"(?:cancel|return|wapas|vapas) (?:mat|nahin?|na) ?(?:karo|karna|karein|kijiye|bhejo|bhejna|le jao)?",
    r"(?:रद्द|कैंसिल|वापस|रिटर्न) (?:मत|नहीं|ना|न)(?: (?:करो|करना|कीजिए|कीजिये|करें|भेजो|भेजिए|ले जाओ))?",
    r"(?:ரத்து|கேன்சல்|ரிட்டர்ன்) (?:செய்ய வேண்டாம்|செய்யாதீர்கள்|பண்ணாதீங்க|பண்ண வேண்டாம்)",
    r"(?:cancel|return) (?:panna venda+m?|panna(?:dh?|th?)\w*)", r"thirupp?i anuppa (?:venda+m?|(?:dh?|th?)\w+)",
    r"திருப்பி (?:அனுப்ப வேண்டாம்|அனுப்பாதீர்கள்|அனுப்பாதீங்க)",
)
NOT_ORDERED = (
    r"(?:never|didn't|didnt|did not|haven't|have not|not) (?:order(?:ed)?|place[d]?|buy|bought)", r"(?:not|isn't) my (?:order|parcel)",
    r"wrong person", r"order (?:hi |toh? |bhi )?nahin? (?:kiya|ki|kara)", r"(?:kuch )?mangaya (?:hi )?nahin?", r"nahin? (?:manga?ya|mang[vw]aya)", r"mang[vw]aya (?:hi )?nahin?",
    r"ऑर्डर (?:ही )?नहीं (?:किया|की|दिया)", r"(?:यह |ये )?(?:ऑर्डर|आर्डर) नहीं", r"नहीं मं?ग[वा]*या", r"मं?गाया (?:ही )?नहीं",
    r"ஆர்டர் (?:செய்யவில்லை|செய்யல|பண்ணல|பண்ணவில்லை|பண்ணவே)", r"என் ஆர்டர் இல்லை", r"order (?:panna(?:la|vill?ai?|ve)\w*)",
)
RETURN_IT = (
    r"cancel(?:led)?", r"(?<!will )(?<!'ll )return(?! (?:home|from|on|by|back|after|to|my call|the call|call)(?![a-z]))", r"will return (?:it|this|the)",
    r"(?:send|take) (?:it |this |the (?:parcel|order) )?back", r"refuse",
    r"(?:wapas|waapas|vapas)(?! (?:aa|pahunch|paise|paisa))", r"lauta (?:do|dena|dijiye)",
    r"रद्द", r"कैंसिल", r"रिटर्न", r"वापस(?! (?:आ|लौट))", r"लौटा (?:दो|दीजिए|दीजिये|दें)", r"ரத்து", r"கேன்சல்", r"ரிட்டர்ன்", r"திருப்பி", r"thirupp?i",
)
# Softer: "don't want it" may only be about the day ("nahi chahiye kal, parso bhejo").
DONT_WANT = (
    r"(?:don't|dont|do not|no longer) (?:want|need)(?! to(?! (?:take|accept|receive|keep)))", r"not interested", r"not needed",
    r"nahin? (?:chahiye|chaiye|lena|lunga|lungi|loonga)", r"mat bhej(?:o|na)", r"zaroorat nahin?",
    r"नहीं (?:चाहिए|चाहिये|लेना|लूंगा|लूंगी|लूँगा|लूँगी)", r"(?:जरूरत|ज़रूरत) नहीं", r"मत भेज(?:ो|ना|िए)",
    r"(?:won't|will not|not going to) (?:take|accept|receive|keep)", r"venda+m?", r"theva(?:i)? ?illai?",
    r"வேண்டாம்", r"தேவையில்லை", r"தேவை இல்லை",
)

# ---------- discount ----------
_DISCOUNT = (r"(?:discount\w*|cash ?back|coupon|refund|money back|compensation|free delivery|for free|free (?:me|mein)|"
             r"\d+ ?% ?off|(?:rs\.? ?)?\d+ (?:rupees |rs )?off|(?:reduce|lower|less) (?:the )?(?:price|amount)|"
             r"(?:paise|paisa|price|rate|daam) (?:thoda )?kam|(?:paise|paisa) (?:wapas|vapas)|"
             r"छूट|डिस्काउंट|रिफंड|कैशबैक|पैसे (?:वापस|कम)|दाम कम|कम (?:करो|कर दो|कीजिए) (?:दाम|पैसे)|मुफ्त|फ्री में|"
             r"தள்ளுபடி|டிஸ்கவுண்ட்|ரீஃபண்ட்|பணம் திரும்ப|விலை(?:யை)? குறை|இலவச)")
NO_DISCOUNT = (
    rf"(?:no|not|don't|dont|do not|without|never)(?: (?:want|need|asking|looking|for|a|any|the|give|get|me|to))* {_DISCOUNT}",
    rf"{_DISCOUNT} (?:nahin?|mat)", rf"{_DISCOUNT} (?:नहीं|मत)", rf"{_DISCOUNT}[^ ]* (?:வேண்டாம்|இல்லை|தேவையில்லை)",
)
OTHERWISE = ("if not", "otherwise", "or else", "nahin? to(?:h)?", "warna", "varna", "नहीं तो", "वरना", "இல்லையென்றால்", "இல்லனா")

# ---------- prepaid ----------
PAY_ONLINE = (r"(?:pay|paying|payment)(?: \w+){0,3} online", r"online (?:pay\w*|kar\w*|de\w*|bhar\w*)", r"online",
              "upi", "gpay", "g pay", "google ?pay", "phone ?pe", "paytm", "prepaid", "pay now", "payment link", "pay link",
              "(?:credit|debit) card", "by card", "net ?banking", "qr(?: code)?", "ऑनलाइन", "यूपीआई", "यूपीआइ", "जीपे", "गूगल पे", "फोनपे", "फोन पे",
              "पेटीएम", "पेमेंट लिंक", "ஆன்லைன", "யுபிஐ", "ஜிபே", "கூகுள் பே", "போன்பே", "போன்பே", "பேடிஎம்")
_ONLINE = r"(?:online|upi|gpay|prepaid|ऑनलाइन|यूपीआई|ஆன்லைனில்|ஆன்லைன்)"
NOT_ONLINE = (rf"(?:can't|cannot|don't|dont|do not|won't|not|no)(?: (?:want|need|of|for|to|pay|have|use|do|be))* {_ONLINE}(?: payment)?",
              rf"{_ONLINE}(?: (?:pay|payment|karna|se|भुगतान|पेमेंट|செலுத்த))* (?:nahin?|नहीं|முடியாது|வேண்டாம்)")

# ---------- already received, and "who are you" ----------
_NOT_THE_PARCEL = r"(?! (?:your|a|an|any|the|no) (?:message|msg|sms|call|link|update|otp))"
RECEIVED = (
    rf"(?:received|recieved){_NOT_THE_PARCEL}", r"(?:already|have) (?:got|collected|been delivered|delivered)",
    r"got (?:it (?:already|yesterday|today|last)|(?:the|my) (?:parcel|order|package|delivery))", r"(?:was|is|got|been) (?:already )?delivered",
    r"(?<!message )(?<!msg )(?<!link )(?<!sms )(?<!call )(?:mil (?:gaya|gayi|chuka|chuki)|deliver ho (?:gaya|gayi|chuka))",
    r"(?<!मैसेज )(?<!लिंक )मिल (?:गया|गई|चुका|चुकी)", r"डिलीवर हो (?:गया|गई|चुका)",
    r"வந்து ?(?:விட்டது|டுச்சு|ருச்சு)", r"வந்தாச்சு", r"கிடைத்து ?விட்டது", r"கிடைச்சி\w*", r"கிடைத்தது", r"வாங்கிட்டேன்",
    r"van(?:dh|th)(?:u?du?ch\w*|a+chu|uruch\w*)", r"kedach\w*|kidaich\w*",
)
# "My neighbour took it": a person near the customer + a verb in the PAST. "My son will take it" is not a match.
_THEIR_PERSON = (r"(?:(?:next ?door )?neighbou?rs?|husband|wife|son|daughter|brother|sister|mother|father|mom|mum|mummy|dad|papa|parents|family|uncle|aunt(?:y|ie)?|"
                 r"cousin|friend|room ?mate|flat ?mate|colleague|maid|watch ?man|(?:security )?guard|security|reception(?:ist)?)")
_HI_PERSON = (rf"(?:{_THEIR_PERSON}|padosi|padosan|biwi|pati|patni|bhai|behe?n|bete|beta|beti|maa|pitaji|chacha|dost|chowkidar|ghar ?wal[oe]n?|"
              r"पडोसी|पडोसन|पति|पत्नी|बीवी|भाई|बहन|बेटे|बेटी|मम्मी|मां|माँ|पापा|पिताजी|चाचा|दोस्त|गार्ड|चौकीदार|वॉचमैन|घर ?वालों)(?: (?:ji|जी))?")
_TA_PERSON = (rf"(?:{_THEIR_PERSON}|(?:amma|appa|thambi|anna|akka|pakkathu ve+t+u?)\w*|"
              r"(?:கணவர்|மனைவி|அம்மா|அப்பா|தம்பி|அண்ணன்|அண்ணா|அக்கா|தங்கை|மகன்|மகள்|நண்பர்|வாட்ச்மேன்|செக்யூரிட்டி|பக்கத்து வீட்ட)[^ ,.?!]*)")
_PARCEL = r"(?:it|this|that|(?:the|my|our) (?:parcel|order|package|delivery|box))"
# Up to 4 words in between, but not a "no", and not another thing than the parcel.
_BETWEEN = r"(?:(?!nahin? |नहीं |paise |paisa |cash |phone |पैसे |फोन |பணம்|இல்ல)[^ ,.?!]+ ){0,4}"
TAKEN_BY_OTHER = (
    rf"{_THEIR_PERSON}(?: (?:has|have|had|already|just|downstairs))* (?:took|taken|collected|got|accepted|picked(?: up)?|has|have|kept) {_PARCEL}(?! back)",
    rf"(?:was|were|got|been|have|had|has|already|they|he) (?:handed|given|gave|delivered|left)(?: {_PARCEL})?(?: over)? (?:to|with) (?:my |our |the )?{_THEIR_PERSON}",
    rf"{_HI_PERSON} (?:ne|ने) {_BETWEEN}(?:le li(?:ya)?|le rakha|rakh li(?:ya)?|(?:receive|collect) kar? ?li?ya|ले लिया|ले ली|ले रखा|रख लिया|लिया था)",
    rf"{_HI_PERSON} (?:ko|को) {_BETWEEN}(?:de di(?:ya)?(?! kar)|diya tha|de gaye|दे दिया|दे दी|दिया था|दे गए)",
    rf"{_TA_PERSON} {_BETWEEN}(?:வாங்கி ?(?:ட்ட|க்கிட்ட|க்கொண்ட|விட்ட|வைத்த|வச்ச|கொண்ட)|வாங்கின(?!ால)|எடுத்து ?(?:ட்ட|க்கிட்ட|க்கொண்ட|விட்ட)|"
    r"va+ngi(?:t+a|kit+a|na(?!l))\w*|eduthu?(?:t+a|kit+a)\w*)",
)
NOT_RECEIVED = (r"(?:not|never|haven't|have not|hasn't|didn't|did not|yet to be|wasn't|isn't)(?: (?:yet|been|even|still|have))* (?:received?|recieved|got|get|delivered)",
                r"(?:parcel|order|saman|delivery)(?: \w+)? nahin? (?:mila|mili|aaya|aayi)", r"(?:पार्सल|ऑर्डर|सामान)(?: \S+)? नहीं (?:मिला|मिली|आया|आई)",
                r"பார்சல் (?:இன்னும் )?(?:வரவில்லை|வரல|கிடைக்கவில்லை|கிடைக்கல)")
ASKS_WHO = (
    r"(?:where|how|why) (?:did|does|is|has) (?:this|that|the|your)(?: (?:message|msg|sms|text|link))? (?:come|coming) (?:from|to me)",
    r"(?:message|msg|sms) (?:kahan|kaha|kidhar) se", r"(?:मैसेज|मेसेज|संदेश) (?:कहां|कहाँ|किधर) से",
    r"who (?:are you|r u|is this|is it)", r"are you (?:a |an )?(?:bot|robot|real|human|genuine|person|ai)", r"which company",
    r"(?:where|how) did you get my (?:number|details)", r"scam\w*", r"(?:is|are) (?:this|it|you) (?:real|genuine|fake|legit)",
    r"(?:aap|tum|ye|yeh) (?:log )?kaun", r"kaun (?:ho|bol\w*|hain?)(?! jeet)", r"(?:आप|तुम|ये|यह) (?:लोग )?कौन", r"कौन (?:हो|हैं|बोल)", r"स्कैम",
    r"(?:நீங்கள்|நீங்க|நீ|இது) யார", r"யார[ு்]? (?:நீங்க|நீ|இது|பேச)", r"மோசடி", r"ஸ்கேம்", r"neenga(?:l)? yaa?ru?", r"yaa?ru? neenga\w*",
)
SCAM_QUESTION = ("frauds?", "fake", "genuine", "legit", "asli", "धोखा", "फ्रॉड", "फर्जी", "ஏமாற்று")  # an insult as a statement, a fair worry as a question

# ---------- needs time: thinking, asking someone, or "I will tell you later" ----------
# The day in "I will tell you tomorrow" belongs to "tell", so it is part of the match and not a delivery day.
_WHEN = r"(?: (?:by|in the|on|again|later|soon|today|tonight|tomorrow|morning|afternoon|evening))*"
_HI_WHEN = r"(?:(?:kal|parso|aaj|abhi|phir|subah|shaam|baad mein|tak|ko|कल|परसों|आज|अभी|फिर|सुबह|शाम|बाद में|तक|को) )*"
_TA_WHEN = r"(?:(?:நாளை|இன்று|பிறகு|அப்புறம்|மாலை|காலை)[^ ]* |(?:na+la\w*|apparam|apuram) )*"
NEEDS_TIME = (
    r"let me (?:think|see|check|decide|ask|confirm)", r"(?:will|(?:i|we)'ll|need to|have to|want to|still|am|i'm) (?:think(?:ing)?|decid(?:e|ing))",
    rf"(?:will|(?:i|we)'ll) (?:let you know|tell you(?! (?:what|why|how|about|that))|inform you|update you|get back(?: to you)?){_WHEN}",
    r"(?:will|(?:i|we)'ll|need to|have to) (?:ask|check with|talk to|discuss with) (?:my|our|the) \w+",
    r"(?:need|want|give (?:me|us)) (?:(?:some|a|little|bit|of|more) )*time", r"(?:not|haven't|didn't) (?:yet )?(?:sure|decided?)(?: yet)?",
    r"(?:ask|message|msg|text) me (?:again )?(?:later|after some time)", r"not now",
    r"soch(?: ?(?:ke|kar))", r"sochn[ae] (?:do|dijiye|hai|padega|ka)", r"soch(?:u+ng[ai]|enge|ta|ti|te)", r"soch rah[aie]", r"pu+ch ?(?:ke|kar)",
    rf"{_HI_WHEN}bata(?:u+ng[ai]|o+ng[ai]|enge|(?:ta|ti|te) (?:hoon|hun|hu|hain))", r"dekh(?:te hain?|enge)", r"pakka nahin?",
    r"(?:thoda|thodi|kuch|aur) (?:sa )?(?:time|samay|waqt|der) (?:do|de do|dijiye|chahiye|lagega)", r"abhi nahin?(?= ?(?:[,.!?]|$))",
    r"सोच ?(?:कर|के|ना|ने|ता|ती|ते|ूंगा|ूंगी|ूँगा|ूँगी|ेंगे| रहा| रही)", r"पूछ ?(?:कर|के)", r"देखते हैं", r"देखेंगे", r"कह नहीं सकत[ाेी]",
    rf"{_HI_WHEN}बता(?:ऊंगा|ऊंगी|ऊँगा|ऊँगी|एंगे|एँगे|(?:ता|ती|ते) (?:हूं|हूँ|हैं))", r"पक्का नहीं", r"अभी नहीं(?= ?(?:[,.!?]|$))",
    r"(?:थोडा|थोडी|कुछ|और) (?:सा )?(?:समय|वक्त|टाइम|देर) (?:दो|दे दो|दें|दीजिए|दीजिये|चाहिए|लगेगा)",
    r"யோசி", rf"{_TA_WHEN}சொல்(?:கிறேன்|றேன்|லுறேன்|லுகிறேன்)", r"(?:கொஞ்சம்|சிறிது) (?:நேரம்|டைம்|அவகாசம்) (?:கொடு|குடு|தா|வேண்டும்|வேணும்)",
    r"முடிவு (?:செய்யவில்லை|பண்ணல)", r"yosi\w*", rf"{_TA_WHEN}sol(?:lu)?(?:ki)?re+n", r"konja?m (?:time|neram) (?:kudu\w*|venum|vendum|tha\w*)",
)

# ---------- the rest ----------
DELIVER = ("deliver(?: it)?", "send(?: it)?", "bring(?: it)?", "(?<!this )(?<!message )come(?! from)", "reattempt", "re-attempt", "try again", "want (?:it|the parcel|my (?:parcel|order))",
           "still want", "bhej\\w*", "bhijwa\\w*", "aa ?jao", "aa ?jana", "aana", "aao", "le aao", "chahiye", "laao",
           "भेज", "भेजो", "भेजना", "भेजिए", "भिजवा", "आ जाइए", "आ जाओ", "आना", "आइए", "चाहिए", "ले आओ",
           # "my son ordered it, I'll take it": accepting the parcel
           r"(?:i'll|i will|we'll|we will|can|will) (?:take|accept|receive|keep|collect) (?:it|this|the)",
           r"(?:le|rakh) (?:lu+nga|lungi|loonga|lenge|leta|lete)", r"(?:ले|रख) (?:लूंगा|लूँगा|लूंगी|लूँगी|लेंगे|लूं)",
           r"(?:எடுத்து|வாங்கி)க்?(?:கிறேன்|கொள்கிறேன்|குறேன்|கறேன்)",
           r"va+nga", r"va+ngi(?!t|n|v|kit)\w*", r"eduth\w*", r"kondu va\w*", r"anuppu\w*", r"ven[ud]\w*m",
           "அனுப்பு", "வாருங்கள்", "வாங்க(?!ி)", "வாங்கி(?:ப்|க்கொள்)", "கொண்டு வா", "வேண்டும்", "வேணும்", "டெலிவரி")
ABUSE = ("idiots?", "useless", "stupid", "wast(?:e|ing) my time", "go to hell", "worst", "shut up", "bloody", "nonsense", "fuck\\w*",
         "bullshit", "shit", "cheaters?", "frauds?", "thieves", "pathetic", "moron\\w*", "bastard\\w*", "get lost",
         "bekaa?r", "pagal", "dima+g (?:mat|kharab)", "bakwas", "ghatiya", "chor", "saa?le", "kutte", "harami\\w*", "chutiy\\w*", "madarch\\w*",
         "bhosd\\w*", "pareshan mat", "बेकार", "पागल", "बकवास", "घटिया", "परेशान मत", "दिमाग मत", "चोर", "साले", "कुत्ते", "कमीने", "हरामी",
         "பயனற்ற", "தொல்லை", "முட்டாள்", "மோசமான", "நாய்", "திருட", "கேவலம")
OFF_TOPIC = ("cricket", "score", "match", "ipl", "football", "weather", "rain", "movie", "film", "song", "joke", "news", "recommend\\w*",
             "good phone", "best phone", "ac+ha phone", "who won", "mausam", "barish", "election", "politics", "recipe",
             "मैच", "क्रिकेट", "मौसम", "बारिश", "फिल्म", "चुटकुला", "अच्छा फोन", "மேட்ச்", "கிரிக்கெட்", "வானிலை", "மழை", "சினிமா", "நல்ல போன்")

YES_WORDS = set("yes yeah yep yup ya sure ok okay k correct right confirm confirmed fine perfect proceed good haan han haa ha haanji "
                "sahi theek thik bilkul zaroor pakka 👍 ✅ हां हाँ जी सही ठीक बिल्कुल पक्का ओके ஆம் ஆமாம் ஆமா சரி சரிதான் சரியே ஓகே உறுதி "
                "aama aamaa aamaam amaam sari seri "
                "go ji".split())
YES_FILLERS = set("please pls it is its it's that that's thats the this all thanks thank you looks sounds ahead do hai hain ji kar karo "
                  "karein dijiye bhai bhaiya sir madam address date slot details i am very है हैं कर दो करो दीजिए करें भाई नन्द பண்ணுங்க செய்யுங்கள் "
                  "இருக்கு நன்றி धन्यवाद 🙏 book done great".split())
NO_WORDS = set("no nope nah nahi nahin nai not wrong incorrect galat नहीं ना गलत இல்லை இல்ல தவறு வேண்டாம் illa illai vendam vendaam".split())
NO_FILLERS = YES_FILLERS | {"correct", "right", "sahi", "सही", "சரி", "wait", "ruko", "rukiye", "ruk", "रुको", "रुकिए", "இருங்க"}
START_YES = YES_WORDS - {"good", "go", "right"}
GREETINGS = set("hi hello hey namaste namaskar thanks thank you thankyou dhanyavaad shukriya नमस्ते नमस्कार धन्यवाद शुक्रिया வணக்கம் நன்றி 🙏 "
                "good morning afternoon evening sir madam ji".split())

REQUESTS = ("rto", "discount", "prepaid", "address", "slot", "received")


@dataclass
class Meaning:
    """What one message means. `yes` is True when it starts with a yes ("yes, tomorrow evening")."""
    intent: str
    yes: bool = False
    no: bool = False
    question: bool = False
    reason: str = ""                                    # for a return
    slot: SlotRequest = field(default_factory=SlotRequest)
    address: AddressParts = field(default_factory=AddressParts)


def is_stop(text):
    """The whole message is "STOP", or it clearly asks us to stop messages. "near bus stop" is neither."""
    return has_word(text, STOP_MESSAGES) or BARE_STOP.match(" ".join(tokens(text))) is not None


def has_stop_sentence(text):
    """One sentence is just "stop", like "STOP. Leave me alone". Checked only when there is no request,
    so "Stop, wait. Deliver on Wednesday" is still a delivery."""
    return any(BARE_STOP.match(part.strip()) for part in re.split(r"[,.!?;\n]+", text))


def is_plain_yes(text):
    """Only yes words, like "Haan sahi hai" or "Yes, correct". A question is not a yes."""
    words = tokens(text)
    return ("?" not in text and any(word in YES_WORDS for word in words)
            and all(word in YES_WORDS or word in YES_FILLERS for word in words))


def is_plain_no(text):
    words = tokens(text)
    return any(word in NO_WORDS for word in words) and all(word in NO_WORDS or word in NO_FILLERS for word in words)


def _needs_time(text, today):
    """True for "let me think" or "I will tell you tomorrow", if the rest of the message has no day, slot or delivery request."""
    rest = word_pattern(NEEDS_TIME).sub(" , ", text)
    if rest == text or has_word(rest, DELIVER):
        return False
    slot = read_slot(rest, today)
    return not (slot.days or slot.slots)


def _find_request(text, raw_text, meaning, in_address, today):
    """Return the request intent in this message, or None."""
    parts, slot = meaning.address, meaning.slot
    if parts.is_full():
        return "address"  # may hold any words: "Discount Store ke paas, House 14, 400021"

    not_received = has_word(text, NOT_RECEIVED)
    if has_word(text, RECEIVED) and not not_received:
        return "received"  # before returns: a delivered parcel cannot be turned back by us
    if has_word(text, TAKEN_BY_OTHER) and not not_received and "?" not in raw_text and not has_word(text, ("if", "agar", "अगर")):
        return "received"  # "my neighbour took it"

    # Take out the negated phrases first, so "don't return it" cannot match "return".
    without_keep = word_pattern(KEEP_PARCEL).sub(" , ", text)
    keep_parcel = without_keep != text
    text = without_keep
    without_discount = word_pattern(NO_DISCOUNT).sub(" , ", text)
    refused_discount = without_discount != text
    text = without_discount
    text = word_pattern(NOT_ONLINE).sub(" , ", text)

    not_ordered = has_word(text, NOT_ORDERED)
    wants_return = not_ordered or has_word(text, RETURN_IT)
    if has_word(text, (_DISCOUNT,)) and not (wants_return and has_word(text, OTHERWISE)):
        return "discount"
    if wants_return:
        meaning.reason = "Customer did not order this" if not_ordered else "Customer does not want the order"
        return "rto"
    if has_word(text, PAY_ONLINE):
        return "prepaid"
    if looks_like_address(raw_text, parts) or (in_address and parts.found() and not slot.found()):
        return "address"
    if _needs_time(text, today):
        return "wait"  # before slot: "I will tell you tomorrow" does not ask for a delivery tomorrow

    off_topic = has_word(text, OFF_TOPIC) and not slot.slots and not has_word(text, DELIVER)
    if slot.found() and not off_topic:
        return "slot"
    if has_word(text, DONT_WANT):
        meaning.reason = "Customer does not want the order"
        return "rto"
    if keep_parcel or not_received or (has_word(text, DELIVER) and not off_topic):
        return "slot"
    if refused_discount and "?" in raw_text:
        return "discount"  # "Why no discount?"
    return None


def understand(raw_text, today, in_address=False, confirming=False):
    """Return the Meaning of one message. `in_address` is True while we are collecting an address."""
    text = normalize(raw_text)
    meaning = Meaning("unsure", slot=read_slot(raw_text, today), address=read_address(raw_text))
    words = tokens(text)
    meaning.yes = bool(words) and words[0] in START_YES
    meaning.no = bool(words) and words[0] in NO_WORDS
    meaning.question = "?" in raw_text

    if is_stop(text):
        meaning.intent = "opt_out"
        return meaning
    without_abuse = word_pattern(ABUSE).sub(" ", text)
    if confirming and is_plain_yes(without_abuse):
        meaning.intent = "yes"
        return meaning
    if confirming and is_plain_no(text):  # here "வேண்டாம்" answers our question; it is not a return
        meaning.intent = "no"
        return meaning

    request = _find_request(text, raw_text, meaning, in_address, today)
    if request:
        meaning.intent = request
    elif has_stop_sentence(text):
        meaning.intent = "opt_out"
    elif has_word(text, ASKS_WHO) or (meaning.question and has_word(text, SCAM_QUESTION)):
        meaning.intent = "who"
    elif without_abuse != text:
        meaning.intent = "abuse"
    elif has_word(text, OFF_TOPIC):
        meaning.intent = "off_topic"
    elif is_plain_yes(text):
        meaning.intent = "yes"
    elif is_plain_no(text):
        meaning.intent = "no"
    elif words and all(word in GREETINGS for word in words):
        meaning.intent = "greeting"
    return meaning
