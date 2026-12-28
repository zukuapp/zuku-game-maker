'use strict';
// Editable rules. Modes: jump, catch, dodge. Paces: relaxed, normal, swift.
const rules = {{config}};
const $ = id => document.getElementById(id);
const field = $('field'), pen = field.getContext('2d');
const {mode, goal, pace, lang, palette} = rules;
const ko = lang === 'ko', hopping = mode === 'jump', catching = mode === 'catch';
const text = (k, e) => ko ? k : e;
const action = hopping ? text('점프', 'Jump') : text('줄 바꾸기', 'Switch');
const paletteSets = {
  dusk: ['#1e2256','#6763ae','#f39693','#ffedb2','#564482','#394278','#1b2655','#8bedd4'],
  dawn: ['#653f84','#e77892','#ffcb80','#fff2c0','#ab5272','#703e66','#392e54','#ffdb84'],
  lagoon: ['#0b405d','#22979d','#fdd895','#f6fbac','#2c8497','#186682','#0d3655','#9cffe8']
};
const [zenith,middle,skyline,sun,far,near,ground,mint] = paletteSets[palette];
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const timeToReach = {relaxed:2.25, normal:1.72, swift:1.36}[pace];
const message = $('notice'), play = $('action'), toggle = $('pause'), reset = $('reset');
const hint = hopping ? text('가시를 뛰어넘어 목표를 채워요.', 'Hop over each thorn.')
  : catching ? text('별과 같은 줄로 이동해요.', 'Switch lanes to catch each star.')
  : text('가시가 없는 줄로 피하세요.', 'Switch lanes to dodge the thorns.');
$('hint').textContent = hint + text(' 탭 또는 스페이스', ' Tap or press Space');
reset.textContent = text('다시 시작','Restart');
let W, H, unit, floor, phase, score=0, elapsed=0, tick=0, lane=0, height=0, velocity=0, grace=0;
let flash = 0, last = performance.now(), raf, accumulator = 0;
const lanes = [1,0,0,1,1,0,1,0,1,0,0,1];
function target() {
  const lane = lanes[score % lanes.length];
  const duration = timeToReach * (1 - Math.min(.24, score * .025));
  return {lane, duration, progress: tick / duration};
}
function ui() {
  const total = score + ' / ' + goal;
  $('score').textContent = total;
  message.textContent = ({
    ready: text('출발할까요?', 'Ready?'), running: '', paused: text('잠깐 쉬는 중', 'Paused'),
    won: text('도착했어요! ', 'You made it! ') + total,
    lost: (catching ? text('별을 놓쳤어요 ', 'Missed a star ') : text('가시에 닿았어요 ', 'Ouch! ')) + total
  })[phase];
  toggle.disabled = !['running','paused'].includes(phase);
  toggle.textContent = phase === 'paused' ? text('계속','Resume') : text('정지','Pause');
  play.textContent = phase === 'running' ? action : phase === 'paused' ? toggle.textContent :
    phase === 'ready' ? text('출발','Start') : text('한 번 더','Try again');
  field.dataset.phase = phase;
}
function begin(ready = false) {
  phase = ready ? 'ready' : 'running';
  score = tick = elapsed = lane = height = velocity = grace = flash = accumulator = 0;
  last = performance.now();
  ui(); redraw();
}
function pause() {
  if (phase !== 'running' && phase !== 'paused') return;
  phase = phase === 'paused' ? 'running' : 'paused';
  last = performance.now();
  ui(); redraw();
}
function tap() {
  if (phase === 'paused') return pause();
  if (phase !== 'running') return begin();
  if (hopping) {
    if (!height) velocity = 4.5;
    else grace = .13;
  } else lane = 1 - lane;
  redraw();
}
function step(dt) {
  elapsed += dt;
  tick += dt;
  flash = Math.max(0, flash - dt);
  if (hopping) {
    grace = Math.max(0, grace - dt);
    height += velocity * dt;
    velocity -= 10 * dt;
    if (height <= 0) {
      height = 0; velocity = grace > 0 ? 4.5 : 0; grace = 0;
    }
  }
  const item = target();
  const contact = Math.abs(1 - item.progress) * W * .79 < 30 * unit;
  const collision = hopping ? (contact && height < .36)
    : catching ? (item.progress >= 1 && item.lane !== lane) : (contact && item.lane === lane);
  if (collision) { phase = 'lost'; return ui(); }
  if (item.progress >= 1 && (catching || !contact)) {
    score++; tick = 0; flash = .32;
    if (score >= goal) phase = 'won';
    ui();
  }
}
function color(fill) { pen.fillStyle = fill; }
function rect(x,y,w,h,c) { color(c); pen.fillRect(x,y,w,h); }
function oval(x,y,w,h,c) {
  color(c); pen.beginPath(); pen.ellipse(x,y,w,h,0,0,Math.PI * 2); pen.fill();
}
function polygon(points,c) {
  color(c); pen.beginPath(); for (const p of points) pen.lineTo(...p); pen.closePath(); pen.fill();
}
function spark(x,y,r,c) {
  polygon([[x,y-r],[x+r*.28,y-r*.27],[x+r,y],[x+r*.26,y+r*.3],
    [x,y+r],[x-r*.28,y+r*.28],[x-r,y],[x-r*.3,y-r*.27]],c);
}
function backdrop() {
  const grad = pen.createLinearGradient(0,0,0,floor);
  grad.addColorStop(0,zenith); grad.addColorStop(.66,middle); grad.addColorStop(1,skyline);
  rect(0,0,W,H,grad);
  const drift = reduced ? 0 : elapsed;
  for (let i=0;i<55;i++) {
    const x = ((i * .754877666 + .017) % 1) * W;
    const y = ((i * .569840291 + .045) % 1) * floor * .64;
    if (i%8) oval(x,y,1.3,1.3,'#fff9ddbb');
    else spark(x,y,5+Math.sin(drift*3+i)*1.2,'#fff5d7');
  }
  const r = Math.min(W*.125, H*.146), sx = W*.764, sy = floor*.348;
  oval(sx,sy,r*1.35,r*1.35,'#fff7a313');
  oval(sx,sy,r*1.15,r*1.15,'#fff7a31e');
  oval(sx,sy,r,r,sun);
  for (let i=0;i<6;i++) {
    const x = ((i * .41 + 1 - drift*.009%1)%1)*1.4*W-.24*W;
    const y = (.18+(i*.398)% .37)*floor;
    oval(x,y,45*unit,4*unit,'#fff5eb4d'); oval(x+10*unit,y-3*unit,24*unit,7*unit,'#fff5eb38');
  }
  for (let layer=0;layer<2;layer++) {
    const pitch = (layer ? 131 : 104)*unit;
    const offset = drift * (layer ? 19 : 9)*unit;
    for (let i=Math.floor(offset/pitch)-1;i<Math.ceil((W+offset)/pitch)+2;i++) {
      const x = i*pitch-offset, h = floor*((layer ? .19 : .34)+Math.sin(i*2.31+layer)*.064);
      oval(x,floor+5,pitch*.87,h,layer ? near : far);
      if (layer) for (let j=1;j<=3;j++) {
        const a = x+(j-2)*16*unit, b = floor-h+14*unit;
        const peak = (j===2?36:20)+(i+j)%7;
        polygon([[a-10*unit,b],[a,b-peak*unit],[a+10*unit,b]],near);
        polygon([[a-12*unit,b+7*unit],[a,b-(peak-12)*unit],[a+12*unit,b+7*unit]],near);
      }
    }
  }
  rect(0,floor,W,H-floor,ground); rect(0,floor,W,4*unit,mint);
  for(let i=0;i<=W/(20*unit)+1;i++){
    const x = i*20*unit - drift*78*unit%(20*unit);
    rect(x,floor+5*unit,10*unit,4*unit,near);
  }
  for(let i=0;i<28;i++){
    const px = ((i*.754877666+1-drift*.046%1)%1)*W;
    const py = floor + (H-floor)*(.4+((i*.569840291)%1)*.54);
    rect(px,py,(i%4+2)*unit,2*unit,near);
  }
  if (!hopping) {
    for(const l of [0,1]) rect(0,baseline(l)+4*unit,W,2*unit,'#ffffff66');
  }
}
function baseline(l) { return hopping ? floor : floor - (l ? .37 : .08)*H; }
function pilot() {
  const x = W*.17, base = baseline(lane), y = base-height*H*.33;
  oval(x,base+1,22*unit,4*unit,'#0e1b4099');
  pen.save(); pen.translate(x,y); pen.scale(unit,unit);
  const bounce = reduced || height ? 0 : Math.sin(elapsed*13)*1.4;
  const fur = '#fff2ce', ink = '#182140', scarf = '#ee4269';
  oval(-8, -4, 9, 4, fur); oval(9,-4,8,4,fur);
  pen.translate(0,bounce-1.4);
  polygon([[-9,-28],[-36,-36+bounce],[-30,-29],[-36,-24],[-12,-21]],scarf);
  oval(-10,-45,6,14,fur); oval(3,-47,5.8,15,fur);
  oval(-10,-46,2.8,9,'#f99691'); oval(3,-48,2.8,10,'#f99691');
  oval(-2,-17,14,14,fur); oval(-2,-23,15,5,scarf);
  oval(1,-35,19,15,fur); oval(9,-36,3,4.5,ink);
  oval(10,-38,1,1,'white'); oval(17,-32,2,1.6,ink); oval(-1,-31,4,2,'#f79a8e');
  oval(-6,-15,5,3,'#edc790'); oval(12,-15,6,3,fur);
  if (flash && !reduced) for(let i=0;i<5;i++)
    spark(22*Math.cos(i*1.2),-64-48*(.32-flash)+12*Math.sin(i*1.2),flash*17,sun);
  pen.restore();
}
function object() {
  if(phase==='won') return;
  const item = target(), x = W*(.96-.79*item.progress);
  const y = baseline(item.lane);
  pen.save(); pen.translate(x,y); pen.scale(unit,unit);
  if(catching) {
    oval(0,-23,24,24,'#fff3aa44'); spark(0,-23,20,ground); spark(0,-23,16,'#ffe773'); spark(0,-23,8,'#fff7dd');
  } else {
    polygon([[-18,0],[-6,-33],[1,-18],[10,-28],[18,0]],ground);
    polygon([[-15,-2],[-6,-27],[0,-12],[9,-22],[15,-2]],'#ff6784');
    polygon([[-11,-6],[-6,-23],[-6,-6]],'#ffcfb7');
  }
  pen.restore();
}
function redraw() { backdrop(); object(); pilot(); }
function resize() {
  const dpr = Math.min(2,window.devicePixelRatio || 1);
  W = Math.max(1,field.clientWidth); H = Math.max(1,field.clientHeight);
  field.width = Math.round(W*dpr); field.height = Math.round(H*dpr);
  pen.setTransform(dpr,0,0,dpr,0,0);
  unit = Math.min(W/520,H/298,1.55); floor = Math.round(H*.858);
  redraw();
}
function frame(now) {
  if (phase === 'running') {
    accumulator += Math.min((now-last)/1000,.08);
    while (accumulator >= 1/120 && phase === 'running') { step(1/120); accumulator -= 1/120; }
    redraw();
  }
  last=now;
  raf=requestAnimationFrame(frame);
}
play.onclick=tap; toggle.onclick=pause; reset.onclick=()=>begin();
field.addEventListener('pointerdown', e=>{if(e.isPrimary && e.button===0) tap();});
window.addEventListener('keydown', e=>{
  if (e.ctrlKey||e.altKey||e.metaKey) return;
  if (['Space','ArrowUp','ArrowDown'].includes(e.code)) {
    if (e.code==='Space' && e.target.tagName==='BUTTON' && e.target.matches(':focus-visible')) return;
    e.preventDefault(); if(!e.repeat) tap();
  } else if(!e.repeat && (e.code==='KeyP'||e.code==='Escape')) pause();
  else if(!e.repeat && e.code==='KeyR') begin();
});
document.addEventListener('visibilitychange',()=>{if(document.hidden && phase==='running') pause();});
window.addEventListener('pagehide',()=>cancelAnimationFrame(raf));
window.addEventListener('pageshow',e=>{if(e.persisted) raf=requestAnimationFrame(frame);});
window.addEventListener('resize',resize);
resize(); begin(true); raf=requestAnimationFrame(frame);
