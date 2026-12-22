# FocusTrack

متتبّع مهام وعادات يومية بيشتغل على جهازك، مبني بـ **Flask** و **SQLite**.

**المطوّر:** [Salah Yasser Ali](https://salahyasse346-collab.github.io/My_Portfolio/) · [GitHub](https://github.com/salahyasse346-collab)

> *Time is the one exploit you can't patch.*

## المميزات

- أقسام للمهام، ولكل قسم لون.
- عرض أسبوعي (من السبت للجمعة) وعرض شهري.
- نسبة إنجاز لكل مهمة ولكل قسم وللفترة كلها.
- سلسلة الأيام المتتالية (Streak).
- رسم بياني للنشاط اليومي.
- أرشفة المهام أو حذفها.
- رابط Notion وروابط خاصة في القائمة الجانبية.
- وضع فاتح ووضع غامق.
- رسالة تهنئة لما تخلّص مهمة.

## المتطلبات

- Linux أو macOS
- Python 3 ومعاه `venv`
- Flask 3 (موجود في `requirements.txt`)

## التثبيت (أول مرة بس)

من داخل فولدر المشروع:

```bash
python3 -m venv salah
source salah/bin/activate
pip install -r requirements.txt
```

## التشغيل

```bash
source salah/bin/activate
python3 app.py
```

وبعدين افتح: <http://127.0.0.1:5555>

لإيقاف البرنامج اضغط `Ctrl + C`.

## التشغيل بسكريبت

اعمل ملف اسمه `tracker.sh` وحط فيه:

```bash
#!/bin/bash

# غيّر المسار ده لمكان المشروع عندك
cd /home/salah/Documents/FocusTrack/FocusTrack/ || exit 1

source salah/bin/activate

echo "FocusTrack  |  GitHub: https://github.com/salahyasse346-collab"
echo "<<< Time is the one exploit you can't patch. >>>"

python3 app.py
```

اديله صلاحية التشغيل مرة واحدة، وشغّله:

```bash
chmod +x tracker.sh
./tracker.sh
```

## طريقة الاستخدام

1. ضيف قسم من **Add a category**.
2. ضيف مهمة من **＋ Task** أو من **Add a task**.
3. علّم على المربع لما تخلّص المهمة.
4. **Archive** بيوقف المهمة ويحتفظ بتاريخها، و **Delete** بيمسحها بتاريخها.

## حساب النسبة

```
النسبة = الأيام اللي علّمت عليها ÷ أيام المهمة في الأسبوع أو الشهر
```

- المهمة بتتحسب من **يوم إضافتها**.
- الأيام اللي لسه ما جتش في الأسبوع أو الشهر داخلة في الحساب.
- الأيام اللي قبل الإضافة، والأيام اللي لسه ما جتش، **مقفولة**.
- المهمة المؤرشفة بتقف من يوم أرشفتها.

## إعدادات اختيارية

| المتغير | وظيفته |
|---|---|
| `FOCUSTRACK_DB` | مسار قاعدة البيانات (الافتراضي `focustrack.db`) |
| `FOCUSTRACK_SECRET_KEY` | مفتاح الجلسة (لو مش موجود بيتعمل في `.secret_key`) |
| `FOCUSTRACK_DEBUG=1` | وضع التصحيح، **ما تشغّلوش على سيرفر عام** |

## ملفات المشروع

| الملف | وظيفته |
|---|---|
| `app.py` | الصفحات والأوامر |
| `db.py` | قاعدة البيانات |
| `metrics.py` | حساب النسب والسلاسل |
| `templates/` و `static/` | الواجهة |
| `tests/` | الاختبارات |

## الاختبارات

```bash
pip install pytest
python -m pytest -q tests
```

