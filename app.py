<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>المربع القديم + المربع الجديد</title>
<style>
  *{box-sizing:border-box;font-family:Arial,sans-serif}
  body{background:#111;color:#fff;margin:0;padding:12px}
  h2{margin:8px 0;font-size:18px}
  .box{background:#1c1c1c;border:2px solid #333;border-radius:12px;padding:12px;margin-bottom:12px}
  .input-row{display:flex;gap:8px;margin-bottom:10px}
  input{flex:1;padding:12px;font-size:20px;text-align:center;border-radius:8px;border:1px solid #444;background:#222;color:#fff;outline:none}
  button{padding:12px 18px;font-size:16px;border:0;border-radius:8px;cursor:pointer;font-weight:bold}
  .add{background:#22c55e;color:#fff}
  .clear{background:#ef4444;color:#fff}
  .history{display:flex;flex-wrap:wrap;gap:6px;min-height:40px}
  .num{width:42px;height:42px;border-radius:8px;display:flex;align-items:center;justify-content:center;font-weight:bold;font-size:16px}
  .small{background:#2563eb}
  .big{background:#dc2626}
  .zero{background:#16a34a}
  .new-square{display:flex;flex-wrap:wrap;gap:10px;min-height:60px}
  .card{flex:1;min-width:100px;background:#222;border:2px solid #444;border-radius:10px;padding:10px;text-align:center}
  .card.small-card{border-color:#3b82f6;background:#1e3a8a}
  .card.big-card{border-color:#ef4444;background:#7f1d1d}
  .card .n{font-size:28px;font-weight:bold}
  .card .s{font-size:14px;margin-top:4px}
  .card .c{font-size:12px;opacity:.8;margin-top:2px}
  .empty{opacity:.6;font-size:14px}
  .info{font-size:13px;opacity:.7;margin-top:6px}
</style>
</head>
<body>

<h2>🎰 المربع القديم - آخر 250 لفة</h2>
<div class="box">
  <div class="input-row">
    <input id="numInput" type="number" min="0" max="36" placeholder="دخل الرقم 0 - 36" />
    <button class="add" onclick="addNumber()">إضافة</button>
    <button class="clear" onclick="clearAll()">مسح</button>
  </div>
  <div id="history" class="history"></div>
  <div class="info" id="countInfo">عدد اللفات: 0 / 250</div>
</div>

<h2>🆕 المربع الجديد - 3 مرات ورا بعض بدون عكس</h2>
<div class="box">
  <div id="newSquare" class="new-square"></div>
  <div class="info">الصغير = 1 إلى 18 | الكبير = 19 إلى 36 | الصفر يكسر السلسلة | إذا جا العكس ينمسح</div>
</div>

<script>
let history = []; // آخر 250 لفة
// لكل رقم: {size: 'small'|'big'|'zero', count: عدد السلسلة}
let streak = {};

function getSize(n){
  if(n === 0) return 'zero';
  if(n >= 1 && n <= 18) return 'small';
  if(n >= 19 && n <= 36) return 'big';
  return null;
}

function rebuild(){
  streak = {};
  for(let i = 0; i < history.length - 1; i++){
    let prev = history[i];
    let curSize = getSize(history[i+1]);
    if(curSize === 'zero'){
      streak[prev] = {size:'zero', count:0};
      continue;
    }
    let old = streak[prev] || {size:null, count:0};
    if(curSize === old.size){
      old.count += 1;
    } else {
      old.count = 1;
    }
    old.size = curSize;
    streak[prev] = old;
  }
}

function addNumber(){
  let input = document.getElementById('numInput');
  let n = parseInt(input.value);
  if(isNaN(n) || n < 0 || n > 36){
    alert('دخل رقم من 0 إلى 36');
    return;
  }
  history.push(n);
  if(history.length > 250){
    history.shift(); // نطلع الأقدم
    rebuild(); // إعادة حساب من جديد لأن الـ 250 تغيرت
  } else {
    // تحديث سلسلة الرقم اللي قبله فقط
    if(history.length >= 2){
      let prev = history[history.length - 2];
      let curSize = getSize(n);
      if(curSize === 'zero'){
        streak[prev] = {size:'zero', count:0};
      } else {
        let old = streak[prev] || {size:null, count:0};
        if(curSize === old.size) old.count += 1;
        else old.count = 1;
        old.size = curSize;
        streak[prev] = old;
      }
    }
  }
  input.value = '';
  input.focus();
  render();
}

function clearAll(){
  history = [];
  streak = {};
  render();
}

function render(){
  // المربع القديم
  let hDiv = document.getElementById('history');
  hDiv.innerHTML = '';
  // نعرض من الأقدم للأجدد
  history.forEach(n => {
    let d = document.createElement('div');
    d.className = 'num ' + getSize(n);
    d.textContent = n;
    hDiv.appendChild(d);
  });
  document.getElementById('countInfo').textContent = 'عدد اللفات: ' + history.length + ' / 250';

  // المربع الجديد - بس اللي سلسلته 3 أو أكثر
  let newDiv = document.getElementById('newSquare');
  newDiv.innerHTML = '';
  let list = [];
  for(let num in streak){
    let s = streak[num];
    if(s.count >= 3 && (s.size === 'small' || s.size === 'big')){
      list.push({number: parseInt(num), size: s.size, count: s.count});
    }
  }
  list.sort((a,b) => a.number - b.number);

  if(list.length === 0){
    newDiv.innerHTML = '<div class="empty">المربع فاضي - مافي رقم سوى 3 مرات ورا بعض للحين</div>';
    return;
  }

  list.forEach(item => {
    let card = document.createElement('div');
    card.className = 'card ' + (item.size === 'small' ? 'small-card' : 'big-card');
    card.innerHTML = `
      <div class="n">${item.number}</div>
      <div class="s">${item.size === 'small' ? 'صغير 1-18' : 'كبير 19-36'}</div>
      <div class="c">${item.count} مرات ورا بعض</div>
    `;
    newDiv.appendChild(card);
  });
}

// Enter يضيف الرقم
document.getElementById('numInput').addEventListener('keydown', function(e){
  if(e.key === 'Enter') addNumber();
});

render();
</script>
</body>
</html>
