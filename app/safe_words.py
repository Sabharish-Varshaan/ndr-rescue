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
# Added for the second AI test, by topic: time, family, verbs, price, travel. Chosen before the test messages were written.
_MORE_ENGLISH = """
weekend weekday hour minute minutes moment while month months year years ago afterwards shortly currently recently usually sometimes
till whenever anytime tonight noon midnight week weeks
mom mum mummy dad papa parents uncle aunt aunty cousin friend friends roommate colleague kids children baby relative relatives
grandmother grandfather somebody everyone maid watchman guard security receptionist
accepting accidentally added agree agreed allow answered arrive arrived arranged ate avoid became began believe borrow bought bring
broke brought buying cancelled canceling cancelling care changed charge checked choose chose closed collected consider convinced
decide decided decision deciding discuss dropped expect expected figure finish finished followed gave gives giving grabbed handed
handle happens happy hate hear heard hold holding hurry kept leaves left likes liked live look looked looking lying makes making mind missed
move moved needs opened paying picked picking plan planned planning prefer promise promised pulled put putting regret reject rejected
remember return returned returning rid run saw scan seen selling settle shift shifted show signed sleeping sort spend spent stay
staying started stopped struggling suggest swipe takes taking thinking thought told took transfer turned understood used using wants
wasted wish wondering worry write wrote
afford amount bargain budget cheaper costly costs costing discounted extra fees half high higher low lower offer offers overpriced
rate reduce reduced rupees rs salary total worth wallet coins digital electronically
abroad arriving back country flight hometown journey leave out reached returns ticket train trip vacation village holiday
anything both each few full guy guys idea instead lot maybe mood much nice none option other others own perhaps possibly
purpose quite rather same side situation stuff such sudden suddenly thing things though through unfortunately useful useless
whole within yourself myself himself herself itself themselves already actually probably definitely honestly simply
could've couldn't shouldn't should've wouldn't weren't hasn't hadn't didnt dont cant wont ive im its lets let's that'll there's what's who's
he's she's they're we're you're we'll they'll you'll he'll she'll we've they've you've i'd we'd they'd
does doing did being were wear size fit fits colour color duplicate copy another different similar
"""
_MORE_ROMAN_HINDI = """
hafta mahine saal ghanta minute minat thodi thoda der turant jaldi baadme pehle pahle kabhi kab hamesha roz aajkal filhal raat savere
mummy papa maa pitaji mama mami chacha chachi bhabhi behen bahen bhaiya didi beti bete bacche bachche parivar gharwale gharwalon
padosi padosan patni dost doston rishtedar saas sasur
aaunga aaungi aaenge aaogey aata aati aate aake aakar jaata jaati jaate jaana jaunga jaungi jayenge jaake jaakar gaya gayi gaye
lautna lautke lautkar lautunga lautungi laut lunga lungi lenge leke lekar leta leti lete liye li lena loon lo dunga dungi denge deke
dekar dena deni di diye do doon dijiye karunga karungi karenge karna karni karne karo karte kiya kiye kar karke karwana
rakhna rakha rakhi rakhenge raha rahi rahe rehna rehta hua hue hui hona hota hoti hote hoon hun hu hain the tha thi
chahta chahti chahte chahiye chahie sochna sochta sochke sochkar puchna puchke puchkar pucha bataunga bataungi batata batati batao
samjha samjhao milta milte mili mile mangwana mangwayi mangaya mangayi kharida kharidna kharid becha bechna lagega lagegi laga lagi
badal badalna badla chhod chhodo chodo chhodna rehne pahunch pahunche pahuncha pahunchunga nikal nikla sakta sakti sakte paunga paungi
paya payi pata maloom yaad bhul bhula galti
daam keemat kimat mehnga mehenga mehnge mehngi sasta saste sasti zyada jyada kam thode rupaye rupay rupya paisa paise nakad nagad
bhugtan kharcha rakam aadha adha tankhwah udhaar chillar jeb
safar yatra gaon shahar sheher videsh train chutti chhutti chhuttiyon ghumne tour
aisa aisi waisa waise vaise kaisi kahin kahi idhar udhar yahin wahin andar neeche upar wajah matlab zarurat zaroorat jarurat
pasand accha achchha acchi bura bekar theek thik sahi galat bilkul sach jhooth zaroor shayad magar par lekin toh to bhi hi na nahi nahin nai
koi kaun kisne kisko kiska jo jise uska uski uske iski iske inka unka unke humne tumne aapne usne maine mujhe tujhe hume humko aapko
mera meri mere tera hamari apna apni apne khud saath dono doosra dusra dusre dusri aur bas
"""
_MORE_HINDI = """
हफ्ता हफ्ते महीना महीने साल घंटा घंटे मिनट देर तुरंत कभी हमेशा रोज आजकल फिलहाल रात सुबह दोपहर जल्द
मम्मी पापा माँ पिताजी मामा मामी चाचा चाची भाभी बहन भैया दीदी बेटी बेटे बच्चे परिवार घरवाले घरवालों पड़ोसी पड़ोसन बीवी दोस्त दोस्तों रिश्तेदार
सास ससुर
आऊंगी आऊँगा आऊँगी आएंगे आता आती आते आकर आए आई जाऊंगा जाऊंगी जाएंगे जाता जाती जाते जाकर जाए जाओ गए लौट लौटना लौटकर लौटूंगा लौटूंगी लौटा
लूंगा लूंगी लेंगे लेकर लेता लेती लेते लिया लिए ली लो दूंगा दूंगी देंगे देकर देता देती दी दीजिए दिए दें करूंगा करूंगी करता करती करते करने करनी किया किए की
कीजिए करवाना रखना रखा रख रखो रखेंगे रहना रहता रहती होना होता होती होते हुई हुए सोचना सोचता सोचती सोचकर पूछना पूछकर पूछा बताना बताऊंगा बताऊंगी बताता
बताती बताओ बताया समझा समझी मिलता मिली मिले मंगवाना मंगवाया मंगाया मंगवाई खरीदा खरीदना खरीद बेचना लगेगा लगा लगी लगती बदल बदलना बदला बदली छोड़ छोड़ो छोड़ना
रहने पहुंच पहुंचा पहुंचूंगा निकल निकला सकता सकती सकते पाऊंगा पाऊंगी पाया पता मालूम याद भूल गलती चाहती चाहता
दाम कीमत महंगा महंगी महंगे सस्ता सस्ती ज्यादा रुपये रुपए रुपया नकद भुगतान पेमेंट खर्च रकम आधा कार्ड कैश उधार जेब छूट
सफर यात्रा गांव शहर विदेश ट्रेन घूमने टूर
ऐसा ऐसी वैसे कैसी कहां कहीं इधर उधर यहीं वहीं अंदर नीचे ऊपर वजह मतलब जरूरत पसंद अच्छी अच्छे बुरा बेकार गलत बिल्कुल सच जरूर मगर
किसने किसको जिसे उसका उसकी उसके उसने इसका इसकी इसके उनका उनके उन्होंने हमने तुमने आपने मैने मुझको हमको तेरा हमारी हमारे आपकी आपके अपना अपनी अपने खुद साथ बिना दोनों
दूसरा दूसरी दूसरे और भी
"""
_MORE_TAMIL = """
வாரம் மாதம் வருடம் நிமிடம் உடனே உடனடியாக எப்போதும் தினமும் இரவு மதியம் சாயங்காலம் நாட்கள் முன்பு முன்னாடி கழித்து வரைக்கும் வரை சீக்கிரம் தாமதம் இனி இனிமேல் நேற்று
அக்கா அண்ணன் தங்கை மகன் மகள் மாமா மாமி அத்தை சித்தி சித்தப்பா பெரியப்பா பெரியம்மா தாத்தா பாட்டி குடும்பம் குழந்தை குழந்தைகள் நண்பர் நண்பன் உறவினர் பக்கத்து வீட்டுக்காரர்
வந்தார் வந்தேன் வந்தது வருவேன் வருவார் வருகிறேன் வருவோம் வரவில்லை வரமுடியாது போனேன் போகிறேன் போயிட்டேன் போயிருக்கேன் போய் போக போனார் திரும்பி திரும்ப திரும்பியதும்
வாங்கினேன் வாங்கினார் வாங்கிட்டார் வாங்கி வாங்கிட்டாங்க வாங்கியாச்சு வாங்கிக்கிட்டாங்க வாங்கணும் எடுத்து எடுத்துட்டார் எடுத்துக்கொண்டார் கொடுங்கள் கொடுங்க கொடுத்தேன் கொடுத்தார் கொடுத்தாச்சு கொடுக்க கொடுப்பீர்களா
கட்ட கட்டலாமா கட்டுகிறேன் கட்டணும் கட்டிடலாமா செலுத்த செலுத்தலாமா செலுத்துகிறேன் செய்ய செய்யலாமா செய்யுங்கள் செய்யுங்க செய்கிறேன் செய்து பண்ண பண்ணலாமா பண்ணுங்க பண்றேன்
சொல்கிறேன் சொல்றேன் சொல்ல சொன்னார் சொன்னேன் கேட்டு கேட்க கேட்டேன் கேட்கணும் யோசித்து யோசிக்கிறேன் யோசிக்கணும் நினைக்கிறேன் நினைத்தேன் முடிவு முடிவெடுக்க பார்த்து பார்க்கலாம் பார்க்கிறேன் பார்ப்போம்
மாறிவிட்டது மாறிடுச்சு மாற்றி மாற்ற மனசு மனம் விரும்பவில்லை விருப்பம் விருப்பமில்லை பிடிக்கவில்லை பிடிக்கல தேவை தேவைப்படாது தேவையில்லை இருக்கிறேன் இருக்கேன் இருக்கு இருக்கிறது இருப்பேன் இருக்கும் இருந்து இருந்தால் இருந்தது
முடியும் முடியல முடிந்தால் தெரியும் தெரியல வேண்டியதில்லை வேணாம் வேணும் ஆகும் ஆகாது ஆச்சு ஆயிடுச்சு விட்டது வைத்தார் வைத்திருக்கிறார் வெச்சுக்கோங்க வைங்க
விலை அதிகம் குறைவு குறைக்க குறைத்து குறைக்கலாமா ரூபாய் காசு பணமா பணத்தை கார்டு கார்டில் கார்ட் சம்பளம் செலவு கம்மி ரொம்ப மலிவாக பாதி கையில் ரொக்கம்
பயணம் ஊர் ஊருக்கு கிராமம் விடுமுறை லீவு ரயில் வெளிநாடு
அங்கே இங்க அங்க எங்க ஏற்கனவே இதற்கு அதற்கு இதுக்கு அதுக்கு என்னுடைய எனது என்னிடம் எங்களுக்கு உங்களுக்கு அவரிடம் அவர்கள் அவங்க யாரோ யாரும் யாராவது வேறு வேற மற்ற நல்ல நல்லா சரியா தவறு ஆனா அல்லது கூட மாதிரி காரணம் பொருள்
"""
_MORE_ROMAN_TAMIL = """
vaaram maasam nimisham udane eppavum iravu saayangalam aprom apuram munnadi seekiram netru naethu inimel ini
magal mama mami athai chithi thatha paati kudumbam kuzhandhai nanbar pakkathu veetukarar
vandhaar vandhen varuven varuvaar varen varala varalai ponen poren poyiten poitu poi thirumbi thirumba vandhadhum
vaanginen vaanginaar vaangitaar vaangitanga vaangiten vaangi eduthu eduthutaar kudunga kuduthen kuduthaar kudukka
katta kattalama katren kattanum pannalama pannunga panren panna seyya sollren solren solla sonnaar sonnen kettu ketkanum
yosikanum yosikiren yosichu nenaikiren mudivu paathu paakalam paakren maaridichu manasu pidikala pidikkala thevai thevaipadadhu irukken iruken
irukku irundhu irundha mudiyum mudiyala theriyum venam aagum aachu aayiduchu vechuko
vilai adhigam jaasthi kammi korachu koraikka rubai kaasu selavu romba paadhi kaiyila card
payanam oor oorla oorukku leave
anga engayum yerkanave idhuku adhuku ennoda ennidam engaluku ungaluku avanga yaaro yaarum nalla thappu aana kooda maadhiri kaaranam porul
"""
# In the shared language lists, but they are names or parts of an address.
_NOT_SAFE = {"jeeta", "house", "near", "gali", "makan"}

SAFE_WORDS = frozenset(
    normalize(" ".join((_ENGLISH, _ROMAN_HINDI, _HINDI, _TAMIL, _ROMAN_TAMIL,
                        _MORE_ENGLISH, _MORE_ROMAN_HINDI, _MORE_HINDI, _MORE_TAMIL, _MORE_ROMAN_TAMIL))).split()
) | {normalize(word) for word in ENGLISH_WORDS | HINGLISH_WORDS} - _NOT_SAFE
