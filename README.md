# মাঠ আদায় ও রিপোর্ট

ইন্টারনেট ছাড়া চলা মাঠ আদায়ের অ্যাপ। পুরো অ্যাপ একটি ফাইল `index.html`। এই repo-তে দুটি স্বয়ংক্রিয় কাজ (GitHub Actions) আছে:
- **ওয়েব অ্যাপ (লিংক):** ফোনে Chrome দিয়ে খুলে "ইনস্টল" করা যায়, একবার খুললে পরে ইন্টারনেট ছাড়াও চলে।
- **Android APK:** একটি বাটন চাপলে GitHub নিজে APK বানিয়ে দেয়।

## ক) লিংক বানানো (GitHub Pages)
1. github.com → **New repository** → নাম দিন (যেমন `field-collection-app`) → **Public** বেছে নিন → Create।
2. **uploading an existing file** চাপুন। আনজিপ করা ফোল্ডারের **সব ফাইল ও ফোল্ডার** টেনে ছেড়ে দিন।
   লুকানো `.github` ফোল্ডারটাও দিতে হবে (Windows Explorer: View → Show → Hidden items চালু করুন)। তারপর **Commit changes**।
3. repo → **Settings → Pages → Build and deployment → Source: GitHub Actions** বেছে নিন।
4. **Actions** ট্যাব → "Publish web app (GitHub Pages)" → **Run workflow**। সবুজ ✔ হলে লিংক পাবেন:
   `https://আপনার-ইউজারনেম.github.io/repo-নাম/`
5. ফোনের Chrome-এ লিংক খুলুন → সেটিংয়ের ভেতরে **"ফোনে অ্যাপ হিসেবে ইনস্টল করুন"** চাপুন (অথবা Chrome মেনু ⋮ → *Install app*)। হোম স্ক্রিনে আইকন আসবে।

## খ) Android APK বানানো
1. repo → **Actions** → **Build Android APK** → **Run workflow** (প্রায় ১০–১৫ মিনিট লাগে)।
2. শেষ হলে ঐ run-এর পাতার নিচে **Artifacts → field-collection-apk** ডাউনলোড করুন। ZIP-এর ভেতরে `app-debug.apk`।
3. APK ফোনে পাঠিয়ে খুলুন, "Install unknown apps" অনুমতি দিন।
   এটা পরীক্ষামূলক (debug) APK, Play Store-এর জন্য নয়। APK-তে প্রিন্ট বাটন পিডিএফ বানিয়ে ফোনের শেয়ার মেনু (হোয়াটসঅ্যাপ, প্রিন্ট, সেভ) খোলে।

## গ) তথ্য দেওয়া
অ্যাপ খুলে **সেটিং → এক্সেল ফাইল দিন** → তিনটি ফাইল একসাথে বাছুন:
- Branch Wise A-C Details Report (হিসাব)
- Branch Wise Member Details Report (NID, পিতা-মাতা)
- Samitee List REGION (সমিতির নাম)

তথ্য ফোনের নিজের ব্রাউজার/অ্যাপেই থাকে। কোথাও পাঠানো হয় না, GitHub-এও যায় না।

## ঘ) গোপনীয়তা ⚠
- এক্সেল ফাইল, `data/` ও `output/` **কখনও commit করবেন না** (`.gitignore` আটকায়)।
- মাস্টার সিস্টেমে বানানো প্যাক ফাইলে NID ও পিতা-মাতার নাম থাকে, ওগুলো GitHub-এ রাখবেন না।
- Pages-এর লিংক Public repo থেকে হলে লিংকটি জানা যে কেউ অ্যাপটি খুলতে পারবে (কিন্তু তথ্য নয়, তথ্য শুধু আপনার ফোনে)। `index.html`-এ লোগো ও ডেভলাপারের যোগাযোগ আছে।

## ঙ) ঐচ্ছিক: মাস্টার সিস্টেম (পাইথন)
আদায়কারীদের জন্য আলাদা ফাইল বানাতে: `python master.py` (Windows: `master.bat`)।
`index.html`, `master.py`, `master.html`, `make_offline.py`, `fc_engine.py` একই ফোল্ডারে থাকতে হবে।

## ফাইল
| ফাইল | কাজ |
|---|---|
| `index.html` | মূল অ্যাপ (তথ্য ছাড়া) |
| `manifest.webmanifest`, `sw.js`, `icon-*.png` | ফোনে ইনস্টল ও অফলাইন চালানোর জন্য |
| `.github/workflows/pages.yml` | লিংক বানায় |
| `.github/workflows/build-apk.yml` | APK বানায় |
| `package.json`, `capacitor.config.json` | APK বানানোর সেটিং |
| `master.py`, `make_offline.py`, `fc_engine.py` | ঐচ্ছিক মাস্টার সিস্টেম |
