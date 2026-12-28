"""Find people's names in what a customer said, on this computer and without a model.

Three signs are used: a list of common Indian names, phrases that announce a person ("my husband …",
"मैं … हूँ"), and an unknown word with a capital letter inside a sentence. A word is unknown if it is
neither in the word list of the FAQ search nor in the ordinary words below.

No list holds every name. This is why the privacy check also hides every word that is not known to
be ordinary, even if it is only a rare word. A name that is spelled like an ordinary word ("Kamal",
"lotus") can still pass, so only the fictional demo customers may be used.
"""

import re
from functools import lru_cache

from app.rag.knowledge import fold, known_words

_TOKEN = re.compile(r"[^\s,.;:।?!()\"“”\[\]|/]+")
_GAP = re.compile(r"[ \t.]*")
# What stands in the text for a hidden detail
MARKER = re.compile(r"\[(?:NAME|PHONE|ADDRESS|PLACE|ID|CONTACT)_\d+\]")

# First names and surnames. Names that are also everyday words ("raj", "kamal") are left out.
_NAMES = """
    aarav aarti aditi aditya agarwal ahmed ajay akash akshay amit amitabh amol amrita anand
    ananya aniket anil anita anjali ankit ankita ansari anuradha anushka aparna arjun arora arun
    aruna asha ashish ashok ashwini avinash banerjee bharat bhat bhatt bhavna bhosale bhushan
    bose chatterjee chaudhary chauhan chavan chetan chitra chopra das deepa deepak deepika
    deshmukh deshpande devendra dinesh divya dixit dubey farhan fatima fernandes gaikwad ganesh
    gaurav gauri geeta ghosh girish gokhale gopal govind gupta gurpreet hari harish harpreet
    hemant imran isha iyer jadhav jagdish jain javed jaya jayesh jitendra joshi jyoti kadam
    kailash kale kapoor karan kartik kaur kavita kavya khan khanna kiran kishore komal krishna
    kulkarni kumar kumari kunal lakshmi lalita lata laxmi madhav madhuri mahesh malhotra manish
    manisha manju manoj mansi meena meera megha mehta menon mishra mohan mohit mukesh mukherjee
    naik nair nandini narendra naresh neelam neha nikhil nilesh nisha nitin omkar padma pallavi
    pandey pankaj parvati patel patil pawar pillai pooja prachi pradeep prakash pramod pranav
    prasad prashant pratik praveen preeti priya priyanka rahul rajan rajendra rajesh rajiv
    rakesh ram raman ramesh rani rao rathore ravi ravindra reddy reena rekha renu reshma ritu
    rohan rohini rohit rupali sachin sagar sameer sandeep sangeeta sanjay sanjeev sarita satish
    savita saxena seema sethi shabana shah shaikh shalini shankar sharad sharma sheetal shetty
    shilpa shinde shivani shreya shubham shukla shweta siddharth singh sinha smita sneha sonal
    sonali sonia srivastava sudha sudhir sujata suman sumit sunil sunita suresh sushma swati
    tanvi tejas thakur tiwari tripathi trivedi uday ujjwal umesh usha vaibhav vandana varma
    varsha varun verma vidya vijay vikas vikram vinay vinod vishal vivek yadav yash yogesh zoya
    अंजलि अग्रवाल अजय अनन्या अनिल अनीता अमित अय्यर अरुण अशोक आरती आशा इमरान उमेश उषा कपूर कविता
    किरण कुमार कुमारी कुलकर्णी कृष्ण कौर खान गणेश गीता गुप्ता गुरप्रीत गोपाल गौरव चोपड़ा चौहान
    जाधव जावेद जैन जोशी ज्योति ठाकुर तिवारी दिनेश दिव्या दीपक दीपिका देशपांडे देशमुख नायर नितिन
    निशा नेहा पटेल पवार पांडे पाटिल पूजा प्रकाश प्रदीप प्रियंका प्रिया फातिमा मनीष मनीषा मनोज
    महेश मिश्रा मीना मीरा मुकेश मेहता मोहन यादव योगेश रमेश रवि राजेश राव राहुल रेखा रेड्डी रोहन
    रोहित लक्ष्मी लता वंदना वर्मा विकास विक्रम विजय विनोद विवेक विशाल शर्मा शाह शिंदे शुक्ला
    शेट्टी श्वेता संगीता संजय संदीप सचिन सतीश सरिता सविता सिंह सिन्हा सीमा सुधा सुनीता सुनील
    सुमन सुरेश स्नेहा स्वाति हरीश
"""
# Ordinary words that the FAQ search does not need
_ORDINARY = """
    a aadha aadhi aadmi aag aaj aakhri aap aapne aaram aata aath aawaz ab abhi about above
    absent accept accepts according achanak achcha achche achchi across actually additional
    adhikari advance advice afraid afternoon afterwards again against agar age agla agle agli
    ago ah ai air airport aisa aisi ajeeb ajib akela akeli alag alarm alert alive allergic
    allergy allowed almost already alright although alvida always am among andar andhera andheri
    angry annoyed annoying another answer answered anymore anytime anyway anywhere apart
    appointment approved apr april area around asap asar ask asked asleep atak atka atki attempt
    aug august aurat authority auto automatically awaaz awaj awake aware awaz awful aye baaki
    baal baarish baat baby bacha bachcha bachche bachi back bad bada badboo badbu bade badhiya
    badi bahar bahut baithe baja bajana bajay bajaye baje bajkar bajta bajti baki balcony band
    bandh bandobast banging bangs baraabar barabar baraf barah barely barf bartan basement
    basically bathroom battery batti bearing bearings beat because becha bechna bed bedroom
    bedsheet bedsheets been beep beeping beeps bees beforehand began begin behind behosh being
    bekar believe bell below belt belts beside besides between beyond bhai bhaiya bhari bharna
    bharta bharti bhookha bhool big bigger bihar bijli bilkul bill billed bimar birthday bit
    black blade blades blanket blankets blast bleach blind blink blinking blinks block blocked
    blood blowing blue bluestar bolt bolts boo book booked booking boond boot bored bosch boss
    both bother bothering bottom bought box bracket brand breaker bright brighter brilliant
    bring broken brought brown bubbles built bukhar bulb bura buri burn burning burnt burst
    bursting bus busy butter button buttons buy buzzing bzzt cabinet cable calendar call called
    caller calling calls came cancell cancelled cancle cannot car care careful carried carrier
    carry case cases casing catch caught cause caused cctv ceiling cell celsius certainly chabi
    chadar chai chair chalta chalti chalu chammach change changed changing char cheaper cheat
    cheated cheating check checked checks checkup cheese chhat chhe chhota chhoti chhutti child
    children chill chilled chingari chingariyan chinta chipak christmas chubhan chup citizen
    clanking class classes click clicking clicks climb clip clock clogged close closed closes
    closing clothes clothing cloudy clunking coffee coil coils coin coins cold colder college
    colour come common company compartment complaining complaint completely computer concerned
    concerning condensation condenser condition confident confirm confirmation confirmed confrm
    confused congratulations constantly continuously cook cooking cooks cool cooler cooling
    cools cord corona costlier cotton cough could countdown couple cover covid crack cracking
    crackle crackles crackling crystals cubes curd current currently curtain curtains customer
    customers cut cycle cycles daag daant dabana dabane dabata dabaya daikin daily dal danger
    dangerous dar dard dark darr darwaza das date dawa dawai dead deaf dec december dedh deep
    deewar defective definitely defrost degree dekhbhal delay delete delhi delicate delighted
    delivery der detergent dhabba dhabbe dhai dhanyawad dheere dhona dhool dhoondh dhoop dhua
    dhuaan dhuan dhulai dhundh diabetic diagnosis dial dialling dialysis did different dim
    dinner dirt dirty disabled disappointed disgusting dishwasher display disturb disturbed
    disturbing diwali do doctor does doing done dono doodh door doors doosra doosri dopahar
    dopeher dost double downstairs drain draining drains drawer drip dripping driver drop
    droplets dry dryer drying du due dukaan dukhi dulhan dusra dusre dusri dust duty each
    earlier eat eating eco eggs eid ek ekdum elderly electric electrical electrician electricity
    electrolux electronic eleven email emergency emptied empty emptying end ended ending ends
    engineer english er error evening every everywhere exactly exam exams excellent except
    excuse executive exhaust exhausted existing expired exploded explosion extremely eye fading
    fail failed failure fall false family fan far farak fark faster fault faulty feb february
    fed feel feeling fell felt festival fever few field fifteen fill filled filling fills filter
    filters final find finish finished fire fish fitted five fix fixes flash flat flicker
    flickering flickers flight flood flooded flooding floor flow flowing flows foam food forgot
    form found four fraud freeze freezing frequently fresh fri friday friend from front frost
    froth frozen fruit fruits frustrated frustrating fully function functioning funeral fungus
    funny fuse gaadi gadbad galat galti game ganda gande gandi garage garam garmi gas gasket
    gate gave gaye gayi geela geele geeli getting ghabra ghanta ghanti gharwale ghee ghoom
    ghumti gir gira giri girl girta girti given glad glass god godrej goes gol goli gone goodbye
    goodness google gradually granddaughter grandfather grandmother grandson grease green
    grinder grinding groceries grocery ground guard guest guests gussa gyarah gym haath had
    hafta hafte haier hair half halka hall hamesha hand handicapped hang hangs happy har hara
    haraam harassed harassing harassment hard hardly has hate have haveli having hawa hazar
    hazard he headache healthy hear heat heater heating heats heavy height held hello helpful
    hence her hers hey hi higher hilna hilta hilti him hindi hinge hinges his hisab hit hitachi
    hm hmm hold holi holiday homemaker honestly horrible hose hoses hospital hostel hostile hot
    hotel hotter however hum humid humidity humming humne hundred hurry hurt husband ice icing
    idea idhar ifb ignore ilaaj ill immediately include included includes including india indian
    indoor information initial inki inko inlet inside install installation installed instead
    instructions insulin interested intermittently interview intezaar inverter irritated
    irritating iski isliye isne istri itna itni its itself jab jagah jahan jaisa jaise jal jala
    jalan jaldi jalne jalta jalti jam jama jammed jamta jamti jan janab january janwar jeans jet
    jhaag jhag jhagda jhatka jidhar jisko job jod joda jodna join jul july jumping jun june
    kaafi kaala kaam kaan kab kabhi kachra kadak kahi kahin kai kaisa kaise kal kala kam kamra
    kamre kamzor kapda kapde kapdon karab katega kayi keep kept key keys keyword kg khali khana
    kharaab kharab khareeda kharida kharidna khatam khatara khatarnak khoon khul khula khuli
    khulta khulti khush khushboo khushi kidhar kids kind kindly kisne kitab kitchen knob knobs
    knock knocked knocking koshish kripya kuch kyu kyun kyunki laal laana labour ladka ladki
    lady lagataar lal lamba lamp lana landlord landmark language large late lately later laundry
    laya layi lazy leaf leak leakage leaking leaks leave leaving left leftovers legs lekin less
    let level lg lid lids lift lifted light lights line lint liquid list liter literally litre
    litres little live lives living lloyd load loaded local location lock locked log longer
    loose lose lost lot lots loud louder loudly low lower lu lunch maaf machhli mad mahina
    mahine maid maine majboor majboori makan maker makes making malik malkin man manager mandir
    manually mar marathi march mareez market marriage masala mask mat match mausam may maybe me
    meal meanwhile meat medicine medicines meeting mehak mehmaan mehman mehnat melt melted
    melting metal midday middle midnight mila milaya milk mine minor minus minute minutes
    missing mistake mode model modes moist moisture mold mon monday money month months moreover
    morning mother motor mould move moved moving msg mud mujhse mum mumbai mushkil must nah naha
    nahin namaskar namaste nap naraz nau naukar naukri nay near nearby nearest nearly neeche
    need neela neend nephew never new newer news niche niece night nikal nikalne nikalta nikalti
    nikla nikle nikli nine nineteen nobody noise noises noisy none nonsense noon normal not
    nothing notice nov november now nowadays nowhere nuksan num number nurse obviously occupied
    oct october odor odour off offer offered offers office offline often oh oil okay old older
    on once one onida online onto open opened opening operation opposite option optional options
    order original other others ours outdoor outlet outside oven overcooks overflow overflowing
    overflows overheating overnight paanch paani paas pachas package pados pagal pahunche paid
    paida pain painting panasonic panch panel panels pani pankha parent parents pareshan
    parivaar parking parso parson partially partly party past pathetic patient patla patra pay
    pays peeche peela peeti pehla pehli pending perfect perhaps permanently phansa phansi phas
    phata phate phati phirbhi phone phoning phoolna physiotherapy pichhe pichhla pichhli pichle
    pipe pizza place plain plastic please pleased pls plug plugged plumber plumbing plus plz pm
    point pointless policy polite poora poori popcorn popping position possibly postpone pour
    pouring powder power powered pranam prayer prayers preferred pregnant prepone present
    presently press pressed pressing pressure pretty probably problem problems process program
    programme puddle puddles puja pull pulled pulley pulling pump puncture pune purana purani
    purifier purifiers push pushed put pyaas quarantine quarter quick quiet quieter quite raasta
    raat raatko rain rakha rakhe rakhi ran randomly rang rangin rarely rat rattling read reason
    reasons recently record recorded recording red refills refund refuse refused regarding
    regret relay released remain remote remove removed rent rented repaired repairing repairs
    repeat repeatedly reply report reported reports reschedule rescheduled reshedule resident
    resolved responded response responsible retired return returning review reviews rha rhe rhi
    rice ridiculous right ring ringing rinse rinsing risk risky road rod room rot rotating
    rotten round roz rozana rubber rubbing rubbish rude ruk ruka ruki rukta rukti rumbling
    running rust rusty saal saamne saans saas saat sabzi sad sadak safai safe safed safely
    safety sahi said salon samajh samasya same samjha samjhe samne sample samsung sand sardi
    saree sarees sasur sat satisfied saturday sau saved savere sawere say schedule scheduled
    scheduling school score scraping scratch scratched screw screws seal seals second seconds
    security seldom sell senior sep separate sept september server setting settings seven shaadi
    shaam shaamko shadi shaft shake shakes shaking sham shanivaar sharp she shelf shelves shift
    shifted shikayat shirt shirts shock shocks shop shopping shor short shorter shortly shramii
    shukriya shuru shut shuts shutting sick side silai since sir sister six sixteen sleep
    sleeping slept slime slot slow slower slowly sludge slush small smaller smell smelling
    smells smoke smoking sms sneezing soaking soap soch society sock socket socks sofa softener
    softly sold somebody someone sometime sometimes somewhere somvaar son sona sony sookha soon
    sooner sorry sound sounds soup space spam spare spark sparking sparks speak speech spelling
    spill spilled spilling spin spinning spins split spoil spoiled spoiling spoils spoke spoken
    spring squeaking squeaks stain stains stand start started starting starts statement station
    status stay stayed stays stench sticking still stink stinking stinks stop stopped stopping
    stops storage store strange strong strongest stuck student study subah subject suddenly suds
    suffering suit suitable suits sun sunai sunday supervisor supply sure surgery surprised
    survive swasth sweating swing swipe switch switched system taala tab tabiyat table tahan
    taiyaar take taken takleef takriban tala talk talked tanav tap tapak tapakta tapakti tareekh
    tarikh taste tea teacher teen teeno tees teesra teesri tel television tell temperature
    temple temporarily ten tenant terrible text tez thak thaka thaki than thand thanda thande
    thandi thank thanks theekhai their theirs them therefore thermometer thermostat they thief
    thik thirsty thirteen thirty thnx though three thrice through thu thumping thursday thus thx
    ticking tight till timer tired tmrw today told tommorow tomorow tomorrow ton tonight tonne
    toofan took toot tootna top totally touch towel towels town traffic train transformer travel
    travelling tray trays tried trip tripping trips trouble true try trying tub tube tue tuesday
    tuition tumne turbo turn turned turning turns tuta tv twelve twenty twice two udaas udhar uh
    ulta um umeed unable unacceptable unavailable undercooks unhappy unhone uniform uniforms
    unit units university unki unknown unko unless unlock unlocks unplug unplugged unsure until
    unusual unwell upar upon upset upstairs urgent us useless uski usme usne usually vacation
    vaccine vahan valid valve vapas vegetable vegetables vegetarian vent vents vibrating
    vibration videocon voice voltage voltas vyast wahin waisa waise wait waited waiting waits
    wajah walk wall waqt warm warmer was wash washed washes washing watchman water weak wear wed
    wedding wednesday week weekend weeks welcome went were wet whatever whatsapp wheelchair
    wheels whenever whereas while whining whirlpool whistling white why widow wind window winter
    wire wires within without wobbles wobbling won won't wonderful wondering wont wool word
    words working works worried worse worst wrong yaad yahin yatra yeah year years yellow yep
    yes yesterday yet young zero zinda zone zor zyada
    अंदर अंधेरा अकेला अकेली अक्टूबर अगस्त अचानक अच्छा अच्छी अच्छे अजीब अटक अटका अतिरिक्त अनुभव
    अप्रैल अभी अर्जेंट अलग अलविदा अस्पताल आइए आइये आई आउटडोर आखिरी आग आज आठ आता आती आते आदमी
    आपने आया आराम आवाज आवाज़ आसपास इंस्टॉल इधर इनडोर इसने ईद उठता उधर उन्होंने उपकरण उम्मीद
    उल्टा उसने ऊपर एड्रेस ऐसा ऐसी ऐसे ऑफिस औरत कंपनी कंप्रेसर कचरा कन्फर्म कपड़े कब कम कमरा कमरे
    करंट करवान करान करेंट कल कहीं कामवाली काला किधर किसने कीजिए कूलिंग कैंसल कॉल कॉलेज कोशिश
    खतरनाक खतरा खराब खरीदते खरीदने खरीदा ख़राब खाना खाने खाली खींच खुश गंदा गंध गड़बड़ गरम गरमी
    गर्म गर्मी गलत गाड़ी गिर गिरकर गिरता गिरती गीला गीली गीले गुरुवार गुस्सा गोल ग्यारह घंटा
    घंटी घटा घटिया घूम घूमता घूमती चाबी चाय चार चाहता चाहती चाहते चिंगारियाँ चिंगारी चिंता
    चिनगारियाँ चिनगारी चिपक चेक चौकीदार छत छह छुएँ छुट्टी छोटा छोटी जगह जनवरी जमता जमती जम जमा जल
    जलने जला जली जहाँ ज़ोर ज़्यादा जुलाई जून जैसा जैसे ज्यादा झटका झाग झूठ टप टपक टाइमर टूट टूटा
    टूटी ट्रे ठंड ठंडक ठंडा ठंडी ठंडे ठण्डा ठीक डर डिस्काउंट डॉक्टर ड्राइवर ढक्कन तकलीफ तबीयत
    तभी तय तापमान तार ताला तीन तीस तीसरा तीसरी तेज तेज़ तेल तोड़ त्योहार थका थकी दफ्तर दरवाज़ा
    दर्द दवा दवाई दस दाग दिवाली दिसंबर दीवार दुकान दुखी दूध दूर दूसरा दूसरी दूसरे देगा देगी देर
    दोनों दोपहर धन्यवाद धीरे धुआँ धुआं धुलाई धूप धूल धो धोखा धोना धोने नंबर नजदीक नज़दीक नमस्कार
    नमस्ते नमी नवंबर नाराज नाराज़ निकल नींद नीचे नीला नुकसान नौ नौकर नौकरी पंखा पंखे पक्का पचास
    पड़ोस पड़ोसन पता परसो परसों परिवार परीक्षा परेशान पहला पहली पहुँचा पहुँचे पहुंचे पाँच पांच
    पानी पास पिछला पिछली पिछले पीछे पुराना पुरानी पुराने पूजा पूरा पूरी प्लग फट फटा फटी फरवरी फल
    फ़ोन फोन फ्यूज फ्यूज़ बंद बगल बगैर बच्चा बच्चे बजाय बजे बटन बड़ा बड़ी बड़े बढ़ा बढ़ाने बत्ती
    बदबू बनवाने बर्फ बर्फ़ बहुत बात बातें बारह बारिश बाहर बिजली बिना बीमार बीस बुक बुखार बुजुर्ग
    बुजुर्गों बुधवार बुरा बुरी बुरे बूंद बेकार बेयरिंग बैठा बैठी ब्रेकर भरता भरती भरोगे भाई भारी
    मंगलवार मई मकान मत मरीज महक महीना महीने माफ माफ़ माफी मार्च मालिक मुझसे मुश्किल मेहमान मैंने
    मोटर मौसम यहीं यात्रा याद यूनिट रंग रद्द रविवार रात रास्ता रिफंड रिमोट रुक रुका रुकी रो रोज
    रोज़ लंच लंबा लड़का लड़की लाओगे लाना लाल लीक लेट लोकेशन वजह वहीं वापस विज़िट वैसा व्यस्त
    शनिवार शहर शादी शाम शिकायत शिफ्ट शुक्रवार शुक्रिया शोर सच सड़क सप्ताह सफेद सब्ज़ी सब्जियाँ
    सब्जी समस्या सवेरे सही सांस सात साबुन सामने साल सितंबर सुखाने सुनाई सुबह सुरक्षित सूखा सूखी
    सूखे सॉकेट सो सोता सोती सोते सोमवार सौ स्कूल स्पिनर स्मेल स्लॉट स्वस्थ स्विच हज़ार हटा हटाओ
    हफ़्ता हफ़्ते हफ्ता हफ्ते हमने हर हवा हाथ हिलता हिलती हेलो हैंडल हैलो होली
"""
_RELATIONS = (
    r"husband|wife|brother|sister|son|daughter|father|mother|mom|dad|uncle|aunt|aunty|neighbou?r"
    r"|friend|cousin|servant|maid|landlord|tenant|roommate"
    r"|pati|patni|biwi|bivi|beta|bete|beti|bhai|bhaiya|behen|bahan|didi|papa|mummy|maa|dost|padosi"
    r"|पति|पत्नी|बीवी|बेटा|बेटे|बेटी|भाई|बहन|दीदी|पापा|मम्मी|माँ|मां|पिता|दोस्त|पड़ोसी"
)
_S, _E = r"(?<![\wऀ-ॣ])", r"(?![\wऀ-ॣ])"
# A name follows these, unless the next word is an ordinary one
_BEFORE_A_NAME = re.compile(
    rf"{_S}(?:i am|i'm|im|this is|myself"
    r"|(?:my |mera |meri |mere )?(?:name|naam|nam)(?:'?s| is| hai)?"
    r"|(?:name|naam|नाम) (?:likhiye|likho|note karo|लिखिए|लिखो)"
    r"|ask for|speak (?:to|with)|talk to|contact|call|with|to|and|aur|और|नाम(?: है)?"
    r"|main|mai|mein|me|मैं|मै|mr|mrs|ms|miss|dr|shri|shree|smt|श्री|श्रीमती|डॉ"
    rf"|(?:{_RELATIONS})(?:'s name)?(?: ka naam| ki naam| का नाम)?(?: is| hai| hain| है| हैं)?)"
    rf"{_E}\.?\s*",
    re.IGNORECASE,
)
# These alone say little ("call tomorrow"), so after them only a capital letter shows a name.
_WEAK = frozenset("call with to and aur और me mein contact".split())  # noqa: SIM905
_AFTER_A_NAME = re.compile(
    r"\s+(?:here|speaking|this side|is my name|mera naam|bol(?:\s+|a?h?i?\s+)?(?:raha|rahi|rha|rhi)"
    r"|बोल\s+(?:रहा|रही)|ji|jee|जी|bhaiya|bhai|sahab|saheb|साहब|uncle|aunty|madam|sir"
    r"|ko\s+(?:phone|call|bolo|bata\w*|bula\w*|milna|de)|को\s+(?:फोन|फ़ोन|कॉल|बोल\S*|बता\S*|बुला\S*|दे\S*)"
    r"|se\s+(?:baat|mil\w*|pooch\w*|puch\w*)|से\s+(?:बात|मिल\S*|पूछ\S*)"
    r"|opens|has (?:the |a )?keys?|lives|stays|darwaza khol\w*|दरवाज़ा खोल\S*"
    r"|will (?:be|open|come|meet|stay|receive)|ghar (?:par|pe|me|mein)|घर (?:पर|पे|में)"
    rf"|naam hai|नाम है|hoon|hun|hu|हूँ|हूं){_E}",
    re.IGNORECASE,
)
_MOST_WORDS = 3

Span = tuple[int, int]


@lru_cache
def _name_list() -> frozenset[str]:
    return frozenset(fold(name) for name in _NAMES.split())


@lru_cache
def _ordinary_words() -> frozenset[str]:
    words = known_words() | {fold(word) for word in f"{_ORDINARY} {_RELATIONS}".split()}
    return frozenset(words | {fold(word) for word in _RELATIONS.split("|")})


def is_ordinary(word: str) -> bool:
    """True for a word that cannot be a name here. Numbers and markers count as ordinary."""
    # "won't" and "wife's", but not the name in "'Zubeda" or "D'Souza"
    word = re.sub(r"(?<=\w)['’](?:s|t|m|d|re|ve|ll)$", "", word, flags=re.I)  # noqa: RUF001
    folded = fold(word)
    if folded in _name_list():
        return False
    parts = folded.split()
    # Single letters, and error codes such as "4E"
    if len(word) < 2 or re.fullmatch(r"\d\w|\w\d", word) or not re.search(r"[^\W\d_]", word):
        return True
    return all(part in _ordinary_words() for part in parts)


def find_names(text: str) -> list[Span]:
    """The positions of everything that looks like a name, in order and without overlaps."""
    tokens = _words_outside_markers(text)
    starts = {match.start(): number for number, match in enumerate(tokens)}
    named: set[int] = set()

    for number, token in enumerate(tokens):
        first = number == 0 or bool(re.search(r"[.!?।]\s*$", text[: token.start()]))
        word = token[0]
        if (_is_listed(word)) or (
            not first and word[0].isupper() and not word.isupper() and not is_ordinary(word)
        ):
            named.add(number)

    for match in _BEFORE_A_NAME.finditer(text):
        lead = match[0].strip(" .").lower()
        following = starts.get(match.end())
        if following is None or is_ordinary(tokens[following][0]):
            continue
        if lead not in _WEAK or tokens[following][0][0].isupper():
            named.add(following)
    for match in _AFTER_A_NAME.finditer(text):
        before = [n for n, token in enumerate(tokens) if token.end() == match.start()]
        if before and not is_ordinary(tokens[before[0]][0]):
            named.add(before[0])

    # One or two unknown words between commas, as in "Tarun, 22 Azad Lane"
    for match in re.finditer(r"(?:^|[,.;।\n])\s*(\S+(?: \S+)?)\s*(?=[,;।\n]|$)", text):
        inside = [n for n, t in enumerate(tokens) if match.start(1) <= t.start() < match.end(1)]
        if inside and not any(is_ordinary(tokens[n][0]) for n in inside):
            named.update(inside)

    # A name often has a second part, which may be unknown on both sides: "Rahul Bhandarkar".
    for number in sorted(named):
        for step in (1, -1):
            place = number + step
            while 0 <= place < len(tokens) and abs(place - number) < _MOST_WORDS:
                left, right = sorted((place, place - step))
                gap = text[tokens[left].end() : tokens[right].start()]
                if not _GAP.fullmatch(gap) or is_ordinary(tokens[place][0]):
                    break
                named.add(place)
                place += step

    spans: list[Span] = []
    for number in sorted(named):
        start, end = tokens[number].span()
        end -= len(suffix[0]) if (suffix := re.search(r"['’]s$", tokens[number][0])) else 0  # noqa: RUF001
        if spans and number - 1 in named and _GAP.fullmatch(text[spans[-1][1] : start]):
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    return spans


def find_unknown_words(text: str) -> list[Span]:
    """Words that are not known to be ordinary. Any of them might be a name or a place."""
    return [word.span() for word in _words_outside_markers(text) if not is_ordinary(word[0])]


def _words_outside_markers(text: str) -> list[re.Match[str]]:
    """Only a real marker is left out. A customer can type a bracket as well."""
    inside = {match.start() + 1 for match in MARKER.finditer(text)}
    return [word for word in _TOKEN.finditer(text) if word.start() not in inside]


def _is_listed(word: str) -> bool:
    word = fold(re.sub(r"['’]s$", "", word))  # noqa: RUF001
    return word in _name_list()
