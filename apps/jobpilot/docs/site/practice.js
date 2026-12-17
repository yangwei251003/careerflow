const q=s=>document.querySelector(s)
const lines=['林小夏 · 应届毕业生','春山大学　自动化专业','工学硕士，研究方向为过程控制','项目：编写生产线巡检脚本。']
const fields=[['姓名','林小夏',0],['学校','春山大学',1],['专业','自动化',1],['学历','本科',2]]
const cards=[['控制工程师','自动化','硕士'],['调试助理','自动化','本科'],['数据标注员','','']]
const levels=['专科','本科','硕士','博士']
function update(index=-1){
 let count=0
 const major=q('#f2').value.trim(),edu=q('#f3').value.trim()
 cards.forEach(([title,m,e],i)=>{
  const el=q('#cards').children[i]
  const dirty=index<0 || index===2 && m || index===3 && e
  el.classList.toggle('changed',Boolean(index>=0&&dirty))
  if(!dirty)return
  count++
  const needs=[]
  if(m&&major!==m)needs.push('核对专业')
  if(e&&levels.indexOf(edu)<levels.indexOf(e))needs.push('核对学历')
  el.innerHTML=`${title}<br><small>${m||'不限专业'} · ${e||'不限学历'}</small><b>${needs.join(' / ')||'示例条件符合'}</b>`
 })
 q('#pilot [role=status]').textContent=index<0?'点击右侧字段查看出处。':`重新核对 ${count} 个岗位，保留 ${cards.length-count} 个。`
}
function init(){
 q('#raw').replaceChildren();q('#checks').replaceChildren();q('#cards').replaceChildren()
 for(const t of lines){const item=document.createElement('li');item.textContent=t;q('#raw').append(item)}
 fields.forEach(([label,value,line],i)=>{
  const row=document.createElement('label')
  row.innerHTML=`${label}<input id="f${i}" maxlength="120" aria-describedby="l${line}">`
  const input=row.querySelector('input')
  input.value=value
  q('#raw').children[line].id='l'+line
  input.onfocus=()=>{Array.from(q('#raw').children).forEach((el,n)=>el.classList.toggle('active',n===line));q('#pilot [role=status]').textContent='原文第 '+(line+1)+' 行　'+lines[line]}
  input.oninput=()=>update(i)
  q('#checks').append(row)
 })
 cards.forEach(()=>q('#cards').append(document.createElement('article')))
 update()
}
q('#restore').onclick=init
init()
