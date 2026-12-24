# ==========================================
# المربع الجديد - كود كامل
# الصغير = 1 الى 18
# الكبير = 19 الى 36
# الصفر = يكسر السلسلة
# الشرط = 3 مرات ورا بعض بدون عكس
# اذا جا العكس = ينمسح
# يحفظ آخر 250 لفة فقط
# ==========================================

history = []  # آخر 250 لفة
streak = {}   # رقم -> [الحجم, العداد]

def get_size(n):
    if n == 0:
        return 'zero'
    if 1 <= n <= 18:
        return 'small'
    if 19 <= n <= 36:
        return 'big'
    return None

def rebuild():
    global streak
    streak = {}
    for i in range(len(history) - 1):
        prev = history[i]
        cur = get_size(history[i + 1])
        if cur == 'zero':
            streak[prev] = ['zero', 0]
            continue
        last, count = streak.get(prev, [None, 0])
        if cur == last:
            count += 1
        else:
            count = 1
        streak[prev] = [cur, count]

def show_old_square():
    print("\n--- المربع القديم - آخر 250 لفة ---")
    print(history)
    print(f"عدد اللفات: {len(history)} / 250")

def show_new_square():
    print("\n=== المربع الجديد ===")
    found = False
    for num in sorted(streak.keys()):
        size, count = streak[num]
        if count >= 3 and size in ['small', 'big']:
            size_ar = 'صغير 1-18' if size == 'small' else 'كبير 19-36'
            print(f"رقم {num} | {size_ar} | {count} مرات ورا بعض")
            found = True
    if not found:
        print("المربع فاضي - مافي رقم سوى 3 مرات ورا بعض")
    print("==================\n")

def add_numbers(numbers):
    global history
    for n in numbers:
        if 0 <= n <= 36:
            history.append(n)
    # نحافظ على آخر 250 فقط
    if len(history) > 250:
        history = history[-250:]
    rebuild()
    show_old_square()
    show_new_square()

def parse_numbers(text):
    # يقبل مسافة أو فاصلة أو سطر جديد
    text = text.replace(',', ' ').replace('\n', ' ')
    nums = []
    for p in text.split():
        try:
            n = int(p)
            if 0 <= n <= 36:
                nums.append(n)
        except:
            pass
    return nums

# ===== 1. أول دفعة - 190 رقم =====
print("الصق الـ 190 رقم أول دفعة (مفصولة بمسافة أو فاصلة) واضغط Enter:")
print("مثال: 5 32 11 0 19 36 ...")
first_text = input("الصق هنا: ")
first_190 = parse_numbers(first_text)

if first_190:
    print(f"\nتم إضافة {len(first_190)} رقم أول دفعة")
    add_numbers(first_190)
else:
    print("\nما دخلت أرقام، نبدأ من صفر")

# ===== 2. بعدها - رقم رقم =====
print("الحين سجل رقم رقم")
print("اكتب خروج عشان توقف")
print("-------------------------")

while True:
    x = input("دخل رقم (0-36): ")
    if x.strip() == "خروج":
        print("تم، شكرا")
        break

    # اذا لصق أكثر من رقم مرة وحدة يقبلها بعد
    nums = parse_numbers(x)
    if not nums:
        print("دخل رقم صحيح من 0 الى 36")
        continue

    add_numbers(nums)
