/* Editable academic deck. Frozen evidence only; no new fitting or retuning. */
const fs=require('fs'),path=require('path');
const BUNDLE=process.env.CODEX_NODE_MODULES||'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1215-218-0_26.1215.218.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules';
process.env.NODE_PATH=[BUNDLE,process.env.NODE_PATH].filter(Boolean).join(path.delimiter);require('module').Module._initPaths();
const PptxGenJS=require(path.join(BUNDLE,'pptxgenjs'));
const {applyTheme}=require('E:/skills/pptx/scripts/apply_theme.js');
const ROOT=process.env.BANGUMI_PRESENTATION_ROOT||path.resolve(__dirname,'..');
const D=JSON.parse(fs.readFileSync(path.join(ROOT,'data/briefing.json'),'utf8'));
const OUT=path.join(ROOT,'slides/Bangumi_时间序列结课汇报_学术简洁版.pptx');
const p=new PptxGenJS();p.layout='LAYOUT_WIDE';p.lang='zh-CN';p.author='时间序列分析课程项目';p.title='早期评分能看准后续口碑吗？';p.subject='Bangumi评分预测与模型稳定性分析';p.company='课程项目';
const T={name:'Bangumi White Academic',headFontFace:'Microsoft YaHei',bodyFontFace:'Microsoft YaHei',colors:{dk1:'29323A',lt1:'FFFFFF',dk2:'68727A',lt2:'F4F5F6',accent1:'47667C',accent2:'7A7166',accent3:'778894',accent4:'6D628F',accent5:'A14C55',accent6:'CBD9E6',hlink:'087F86',folHlink:'6D628F'}};
p.theme={headFontFace:T.headFontFace,bodyFontFace:T.bodyFontFace};const C=p.SchemeColor;
for(const dark of [false,true])p.defineSlideMaster({title:dark?'DARK':'LIGHT',background:{color:C.background2},objects:[
 {rect:{x:.25,y:.2,w:12.83,h:7.1,fill:{color:C.background1},line:{color:C.accent6,width:1.1}}},
 {rect:{x:.25,y:.2,w:12.83,h:1.06,fill:{color:'F1F3F5'},line:{color:'F1F3F5'}}},
 {text:{text:'时间序列分析  /  课程研究汇报',options:{x:.65,y:.24,w:7.8,h:.2,fontSize:10,color:C.text2,margin:0,isTextBox:true}}},
 {placeholder:{options:{name:'title',type:'title',x:.65,y:.58,w:12.0,h:.57,fontSize:31,bold:true,align:'left',color:C.text1,margin:0}}},
 {line:{x:.48,y:6.85,w:12.37,h:0,line:{color:C.accent6,width:.8}}},
 {placeholder:{options:{name:'body',type:'body',x:.65,y:6.97,w:11.38,h:.3,fontSize:10,color:C.text2,margin:0}}}
],slideNumber:{x:12.35,y:7.06,w:.35,h:.23,fontSize:11,bold:true,color:C.text1,margin:0}});
let section='问题与数据';p.addSection({title:section});
const notes=[],manifest={design_revision:'White academic layout; concise on-screen Chinese; full explanations retained in notes',design_references:['https://dmqa.korea.ac.kr/uploads/seminar/Applications%20of%20Diffusion%20Models.pdf','https://www.qcshub.org/branding.html'],main_slides:14,backup_slides:6,source_sha256:D.source_sha256,charts:[],tables:[],example_selection:D.example_selection};
function tx(s,text,x,y,w,h,size=22,opt={}){s.addText(text,{x,y,w,h,fontSize:size,color:C.text1,margin:0,isTextBox:true,valign:'top',...opt});}
function slide(title,source,dark=false){const s=p.addSlide({masterName:dark?'DARK':'LIGHT',sectionTitle:section});s.hidden=section.startsWith('备份');s._number=notes.length+1;s.addText(title,{placeholder:'title'});s.addText(source,{placeholder:'body'});const stage=s._number<=1?'01  研究问题':s._number<=3?'02  数据与统计':s._number<=9?'03  模型与输入输出':s._number<=14?'04  评价、证据与判断':'附录  数据与文献';tx(s,stage,9.4,.25,3.25,.2,10,{color:C.text2,align:'right'});return s;}
function next(title){section=title;p.addSection({title});}
function note(s,title,text,seconds,refs=[],cue=''){notes.push({slide:notes.length+1,title,text,seconds,cue,refs});s.addNotes(`【${seconds?seconds+'秒主讲':'备份页，不计入主讲'}】\n${text}\n\n指图：${cue}\n\n参考文献：\n${refs.map(id=>{const r=D.references.find(r=>r.id===id);return `[${id}] ${r.short}. ${r.title}. ${r.url}`}).join('\n')}\n\n实证数字：004_capacity_robustness/report及statistics；幻灯片数据摘录和源文件SHA256见bangumi_presentation/data/briefing.json。本图若标示教学示意，则不表示真实网络内部轨迹。\n版式资料：高丽大学DMQA公开研讨汇报 https://dmqa.korea.ac.kr/uploads/seminar/Applications%20of%20Diffusion%20Models.pdf ；另查看牛津物理QCS Hub公开模板 https://www.qcshub.org/branding.html 。本版根据用户要求自行绘制页框、页眉与模型分区，不包含这些高校标识，未直接套用机构模板。详见docs/模板与版式参考.md。`);}
function tone(s){return [6,7].includes(s._number)?C.accent1:[8,9].includes(s._number)?C.accent2:C.accent3;}
function tint(color){return color===C.accent1?'EDF7F6':color===C.accent2?'FCF5E8':color===C.accent5?'F9F0F2':'F0F5FA';}
function box(s,title,body,x,y,w,h,{color=tone(s),dark=false,size=20}={}){s.addShape(p.ShapeType.rect,{x,y,w,h,fill:{color:C.background1},line:{color:'B7C1C8',width:.9}});tx(s,title,x+.18,y+.14,w-.36,.4,22,{bold:true,color:C.text1});if(body)tx(s,body,x+.2,y+.78,w-.4,h-.87,size,{color:C.text1});}
function arr(s,x,y,w=.5,dark=false){if(w<.4){s.addShape(p.ShapeType.line,{x:x+.015,y:y+.19,w:w-.03,h:0,line:{color:C.accent3,width:1.4,endArrowType:'triangle'}});return;}tx(s,'→',x,y,w,.54,w<.5?25:28,{align:'center',color:C.accent1});}
function line(s,x,y,w,h=0,color=C.accent3){s.addShape(p.ShapeType.line,{x,y,w,h,line:{color,width:1.6}});}
function takeaway(s,text,y=6.0){y=Math.min(y,6.23);tx(s,text,.82,y,11.67,.48,21,{bold:true,color:C.accent1});}
function table(s,rows,x,y,w,colW,size=18,opt={}){manifest.tables.push({slide:notes.length+1,rows:JSON.parse(JSON.stringify(rows))});const cells=rows.map((r,i)=>r.map(text=>({text:String(text),options:i?{fill:i%2?'FFFFFF':'F8F9FA'}:{bold:true,fill:'EDF0F2',color:C.text1}})));s.addTable(cells,{x,y,w,colW,fontSize:size,color:C.text1,margin:.13,border:{type:'solid',pt:.7,color:'BCCDDC'},fill:C.background1,autoPage:false,rowH:.5,...opt});}
function chart(s,type,series,x,y,w,h,opt={}){manifest.charts.push({slide:notes.length+1,series:JSON.parse(JSON.stringify(series)),kind:type});s.addShape(p.ShapeType.rect,{x:x-.04,y:y-.04,w:w+.08,h:h+.08,fill:{color:C.background1},line:{color:C.accent6,width:.8}});s.addChart(type,series,{x,y,w,h,showTitle:false,showLegend:series.length>1,legendPos:'b',legendFontSize:12,legendFontFace:'+mn-lt',chartColors:['929CA5','47667C','8A7F72','777777'],showBorder:false,showShadow:false,catAxisLabelFontFace:'+mn-lt',valAxisLabelFontFace:'+mn-lt',catAxisTitleFontFace:'+mn-lt',valAxisTitleFontFace:'+mn-lt',catAxisLabelFontSize:12,valAxisLabelFontSize:12,catAxisLabelColor:T.colors.dk2,valAxisLabelColor:T.colors.dk2,catGridLine:{style:'none'},valGridLine:{color:'DCE5E7',size:.5},showValue:false,showMarker:false,lineSize:2,showCatName:false,...opt});}
const f=(v,n=3)=>Number(v).toFixed(n),pct=v=>(100*Number(v)).toFixed(1)+'%';
const pooled=(m,k,o=3)=>Number(D.pooled.find(r=>r.model===m&&Number(r.origin)===o)[k]);
const E=D.example;
const ex=m=>E.models[m].prediction;
const stat=(variable)=>D.statistics.summary.find(r=>r.subset==='quarterly_test346'&&r.variable===variable);
function weeklyTable(s,x,y,w){table(s,[['周龄','平台评分','评分人数','分歧 SD'],...E.display_rows],x,y,w,[w*.16,w*.28,w*.28,w*.28],18);}
// 01: Dataset and concrete forecasting task.
{
 const s=slide('数据集：Bangumi 动画评分历史','来源：[1] Bangumi官方历史归档；616部为有效资料池，346部为三个季度不重复测试作品。');
 tx(s,'想知道：开播不久的评分，能否预测后续口碑？',.8,1.65,11.7,.5,27,{bold:true});
 [['数据来源','Bangumi历史归档\n评分 · 人数 · 分歧'],['有效资料池','616 部作品\n具备共同有效评分条件'],['本次测试','346 部作品\n来自三个季度队列']].forEach((r,i)=>{box(s,...r,.8+i*4.2,2.65,3.35,1.85,{size:20});if(i<2)arr(s,4.32+i*4.2,3.4);});
 tx(s,'第3／4周已知信息',1.0,5.15,4.4,.5,25,{bold:true,color:C.accent1});
 arr(s,5.7,5.15,.7);tx(s,'第12周平台评分',7.1,5.15,5.1,.5,25,{bold:true,color:C.accent1});
 tx(s,'用途：判断早期评分的参考价值。',.8,6.25,11.7,.4,21);
 note(s,'数据集与任务','我使用Bangumi官方历史归档，研究动画早期平台评分的参考价值。共同有效评分条件下的资料池有616部，三个季度互不重复的测试作品共346部。每部作品从第三周或第四周出发，预测第十二周的平台评分。这是固定时点的平台评价，并非客观质量，也不是永远不变的最终评分。',40,[1,2],'先解释来源和两个样本口径，再从早期起点指向第12周目标。');
}
// 02: A real, deterministically selected work.
{
 const s=slide('数据结构：同一部作品，留下多个历史快照','来源：[1]；表为实验004真实样本 #'+E.subject_id+'，按已知评分人数中位次序选取，不按预测效果挑选。');
 tx(s,'一行记录：某部作品在某周的状态',.8,1.42,11.8,.5,25,{bold:true,color:C.accent1});
 weeklyTable(s,.8,2.25,6.45);
 tx(s,'真实样本 #'+E.subject_id+'｜按首播日期对齐周龄',.8,5.25,6.45,.5,17,{color:C.text2});
 box(s,'模型可读取的部分','输入：前3／4周的历史',7.8,2.25,4.7,1.85,{size:20});
 box(s,'将来才知道的答案',`第12周评分 = ${f(E.target_score,1)}\n仅在回测时核对`,7.8,4.38,4.7,1.85,{color:C.accent2,size:20});
 tx(s,'资料池616部；季度测试346部，每部有两个预测起点。',.8,6.36,11.8,.35,17);
 note(s,'数据结构','原始资料来自Bangumi历史归档，表格展示同一部作品前四周的真实记录。平台评分是预测对象；评分人数表示已有多少评分；分歧SD表示观众打分分散程度。按首播日期把不同动画对齐到相同周龄，预测时只读截止时点已知的历史。完整资料池有616部，三个季度测试共346部，同一作品的两个起点不能当成两个独立作品。',45,[1],'逐列解释四个字段，再指右侧输入与将来答案的区别。');
}
// 03: Historical snapshots become a leakage-aware model panel.
{
 const s=slide('预处理：把历史快照变成可比较的样本','来源：[1]；本项目build_snapshot_features.py、build_experiment_data.py与实验004；图为处理步骤示意。');
 [['历史快照','按首播日期\n对齐到第1、2、3、4周'],['评分与缺失','保留有效评分标记\n缺评分不当作低分'],['固定预测目标','输入截止到第3／4周\n答案固定为第12周']].forEach((r,i)=>{box(s,...r,.8+i*4.2,1.8,3.35,1.8,{size:19});if(i<2)arr(s,4.32+i*4.2,2.5);});
 box(s,'统一输入形状','第3周起点：3周历史 + 1周掩码\n第4周起点：4周完整历史',.8,4.2,5.6,1.7,{size:21});
 box(s,'只用训练数据计算缩放参数','人数先取 log(1+n)\nx′ = (x − μ训练) / σ训练',6.9,4.2,5.6,1.7,{size:21});
 takeaway(s,'先限制信息能看到哪里，再把数据交给模型。',6.3);
 note(s,'预处理','首先把历史归档按首播日期对齐到周龄，预测时只读取截止日期前可用的信息。缺评分保留有效标记，不能填成真实低分。每个样本最多四周，第三周起点用掩码屏蔽第四周；人数取log加一压缩尺度。标准化参数只由训练数据计算。预测答案统一固定为第十二周评分，这样不同作品和模型才可比较。',50,[1,2],'按上方三个步骤读，再解释下方掩码与训练集标准化。');
}
next('三个模型：输入与输出');
// 04 Ridge input.
{
 const s=slide('使用哪些模型？先从简单方法开始','方法：[2] 强简单基线；完整历史Ridge为本项目实现：训练集标准化、验证集选正则强度。');
 tx(s,'评分延续  →  Ridge  →  Transformer  →  DDPM',.8,1.45,11.7,.5,25,{bold:true,color:C.accent1});
 box(s,'评分直接延续','预测值 = 当前评分\n无需训练',.8,2.2,5.6,1.6,{size:20});
 box(s,'完整历史 Ridge','输入同一段历史\n用正则化约束系数',6.9,2.2,5.6,1.6,{size:20});
 [['4周 × 10变量','评分、人数、分歧、收藏等'],['展开 + 缺失掩码','40个历史值 + 4个掩码'],['训练期标准化','再学习未来评分的修正']].forEach((a,i)=>{box(s,...a,.8+i*4.2,4.15,3.35,1.65,{size:17});if(i<2)arr(s,4.32+i*4.2,4.7);});
 takeaway(s,'作用：检验简单的线性关系能解释多少。',6.05);
 note(s,'统计模型输入','先解释两个参照。评分延续只读取当前评分，完全不用训练。完整历史岭回归读取与深度模型相同的历史信息，把四周十变量展开，再加四个缺失掩码，标准化后学习未来评分的修正。岭回归的惩罚项限制过大的系数，所以它既是统计方法，也是复杂模型需要面对的简单参照。',25,[2],'区分左边的无训练延续与右边的历史Ridge。');
}
// 05 Ridge output with real example.
{
 const s=slide('Ridge 输出：当前评分 + 修正','实验004真实样本 #'+E.subject_id+'（第4周起点）；单个样本用于说明计算，整体优劣看全队列。');
 const rp=ex('Ridge_full_history'),diff=rp-E.current_score;
 [['当前评分',f(E.current_score,2)],['Ridge预测修正',(diff>=0?'+':'')+f(diff,3)],['第12周预测',f(rp,3)]].forEach((a,i)=>{box(s,a[0],a[1],.8+i*4.2,2.05,3.35,1.75,{size:34});if(i<2)tx(s,i===0?'+':'=',4.3+i*4.2,2.73,.5,.6,30,{align:'center',color:C.accent1});});
 tx(s,'ŷ₁₂ = Sₖ + f(历史特征)',.9,4.35,7.4,.6,31,{bold:true,color:C.accent1});
 table(s,[['同一作品','延续','Ridge','真实第12周'],['评分',f(E.current_score,2),f(rp,3),f(E.target_score,2)]],.8,5.25,11.7,[3.3,2.6,2.8,3.0],20);
 note(s,'统计模型输出','岭回归输出一个数，表示预计在当前评分上修正多少，再加回当前评分。这个真实样本当前是3.9，模型修正约加0.055，预测约3.955，实际第十二周是3.8。这个例子中修正反而更差，所以不能用一部作品证明模型有效。模型输出只有一个第十二周评分，不是一整条未来曲线。',25,[2],'按加法从左读到右，再与实际值比较。');
}
// 06 Transformer input.
{
 const s=slide('Transformer 输入：按周排列的历史','[3] Vaswani et al., 2017；相对评分参照受[5]启发；本项目是短历史标量预测，不是长序列原论文复现。');
 tx(s,'输入矩阵｜行对应周，列对应变量',.8,1.5,6.0,.4,22,{bold:true,color:C.accent1});
 weeklyTable(s,.8,2.08,5.65);
 tx(s,'显示4列；原始实际输入为10变量',.8,5.05,5.65,.4,17,{color:C.text2});
 tx(s,'第3周起点：',.8,5.65,1.7,.4,18,{bold:true});
 ['第1周','第2周','第3周','第4周'].forEach((v,i)=>{s.addShape(p.ShapeType.rect,{x:2.55+i*.98,y:5.53,w:.85,h:.53,fill:{color:i===3?'E7EBF0':'D8EFED'},line:{color:i===3?C.accent6:C.accent1,width:.8,dashType:i===3?'dash':'solid'}});tx(s,i===3?'屏蔽':v,2.6+i*.98,5.66,.75,.3,15,{align:'center',color:i===3?C.text2:C.accent1,bold:true});});
 box(s,'位置编码 + 掩码','保留周的顺序\n屏蔽尚未出现的第4周',7.15,1.75,5.35,2.05,{size:20});
 tx(s,'改进：围绕当前评分，学习变化。',7.35,4.5,4.95,.9,21,{color:C.accent1,bold:true});
 takeaway(s,'作用：学习不同周、不同变量之间的关系。',6.36);
 note(s,'Transformer输入','Transformer没有把每周历史直接压成一串摘要，而是保留每周各变量的位置。位置编码告诉它先后顺序，第三周预测时屏蔽尚未发生的第四周。本轮组合配方把评分改成相对当前评分的差，同时额外保留当前评分，因此变成十一通道。这样模型尝试学习的是变化，而不是从头猜一个绝对分数。',30,[3,5],'左边指一行是一周，再指右边相对评分与掩码。');
}
// 07 Transformer output.
{
 const s=slide('Transformer 输出：一个第12周评分','[3,5]；实验004：三随机种子分别训练，验证期选配方与修正系数；最后平均三个点预测。');
 [['每周历史','序列 + 位置 + 掩码'],['注意力编码','组合历史中的信息'],['预测评分修正','输出一个标量 Δ̂']].forEach((a,i)=>{box(s,...a,.8+i*4.2,1.85,3.35,1.7,{size:19});if(i<2)arr(s,4.32+i*4.2,2.4);});
 box(s,'加回当前评分',`ŷ₁₂ = Sₖ + α Δ̂\n三个种子结果取平均`,.8,4.1,5.8,1.7,{size:24});
 box(s,'真实样本 #'+E.subject_id,`当前 ${f(E.current_score,2)}  →  TF预测 ${f(ex('Ensemble_TF'),3)}\n实际第12周 ${f(E.target_score,2)}`,7.1,4.1,5.4,1.7,{size:23});
 tx(s,'改进思路：以当前评分为起点，只学习修正。',.8,6.24,11.8,.45,18,{bold:true,color:C.accent1});
 note(s,'Transformer输出','注意力编码后接一个输出头，预测的仍然只有一个评分修正，加回当前评分得到第十二周预测。这里还做了三个随机种子的平均，减少单次训练的偶然性。组合改进包括缩小模型、采用绝对误差目标和从零修正开始，但这些是一起改的，因此不能单独宣称某一项导致提升。',30,[3,5],'先指输出一个标量，再读样本；强调三次训练取平均。');
}
// 08 DDPM input/process, editable semantic diagram.
{
 const s=slide('DDPM 输入：历史条件 + 随机噪声','[4] Ho et al., 2020；[6] Salimans & Ho, 2022；下图为过程教学示意，不是实际去噪中间轨迹。');
 box(s,'固定：历史条件','前3／4周多变量序列\n经 Transformer 编码',.8,1.8,3.35,1.75,{color:C.accent1,size:19});
 box(s,'随机：噪声状态','初始噪声 z₅₀ ~ N(0,1)\n每次抽样重新生成',.8,4.0,3.35,1.75,{color:C.accent3,size:19});
 arr(s,4.22,2.5,.48);arr(s,4.22,4.65,.48);
 box(s,'条件去噪网络','历史条件 + 噪声\n\n反复去噪50步',4.9,2.1,4.05,3.65,{color:C.accent1,size:20});
 arr(s,9.1,3.58,.5);
 box(s,'生成结果','生成一个修正值\n\n多次抽样得到分布',9.85,2.1,2.65,3.65,{color:C.accent2,size:18});
 takeaway(s,'作用：用多个可能结果，描述预测的不确定性。',6.24);
 note(s,'DDPM输入与去噪过程','Transformer给出一个中心值，但同样的历史可能对应不同后续结果，所以再尝试DDPM。它一边接收固定的历史条件，一边接收新抽取的噪声，重复五十次去噪，得到一个可能的评分变化。训练时能对已有答案加噪来学习，预测时不能看到未来答案。这里的图只解释流程，不是网络真实中间轨迹。DDPM内部也使用了Transformer作为历史编码器。',40,[3,4,6],'分清固定历史和每次重抽噪声，再从50步读到输出。');
}
// 09 DDPM output uses stored real mixture samples.
{
 const s=slide('DDPM 输出：第12周评分的预测分布','实验004真实样本 #'+E.subject_id+'；200次抽样/种子 × 3种子 = 600；图为存档后处理后样本。[7] 概率预测。');
 tx(s,'横轴：未来平台总评分；纵轴：600次抽样中的频数',.8,1.45,11.8,.45,21,{bold:true});
 chart(s,p.ChartType.bar,[{name:'频数',labels:E.distribution.labels,values:E.distribution.counts}],.65,2.05,7.4,3.8,{showLegend:false,barDir:'col',gapSize:5,chartColors:['7A8994'],catAxisLabelFontSize:10,catAxisLabelFrequency:'4',catAxisLabelRotate:0,catAxisTitle:'第12周平台评分',showCatAxisTitle:true});
 box(s,'从分布读取答案',`中位数：${f(E.distribution.q50,2)}\n90%预测区间：\n[${f(E.distribution.q05,2)}, ${f(E.distribution.q95,2)}]\n实际评分：${f(E.target_score,2)}`,8.55,2.05,3.95,3.5,{color:C.accent2,size:23});
 takeaway(s,'这里的分布，描述未来平台评分的不确定性。',6.2);
 note(s,'DDPM输出分布','把去噪过程重复很多次，就得到同一部作品未来平台评分的分布。每个种子抽两百次，三个种子合成六百次。这个真实样本的中位数约3.87，百分之九十区间约3.38到4.37，实际评分3.8落在里面。一个样本落入区间不能证明可靠，还要看整批覆盖率和区间宽度。这里不是观众各自打几分的分布，也不是未来每周的评分路径。',35,[4,7],'指直方图一根柱代表抽样评分落入该区间的次数。');
}
next('评价与证据');
// 10 Evaluation design.
{
 const s=slide('评价设计：用更早的数据学习，预测更晚的作品','[2] FPP3 第5章；实验004/protocol.json；季度队列按预测起点时间组织，训练与验证标签均须事先可用。');
 tx(s,'每一轮都遵守：训练 → 验证选择 → 后来作品的测试',.8,1.5,11.8,.5,25,{bold:true,color:C.accent1});
 const rr=[['预测起点队列','训练作品','验证作品','测试作品'],['2026 Q1','125','48','105'],['2026 Q2','239','48','117'],['2026 Q3','353','48','124']];
 table(s,rr,.8,2.35,7.15,[2.45,1.55,1.55,1.6],21,{rowH:.6});
 box(s,'保持三件事一致','同一作品不跨组\n验证集选模型\n测试集核对结果',8.45,2.35,4.05,2.85,{size:20});
 [['训练','学习参数',C.accent3],['验证','选配方与校准',C.accent1],['测试','核对未来误差',C.accent2]].forEach((r,i)=>{s.addShape(p.ShapeType.rect,{x:.8+i*2.5,y:5.45,w:2.1,h:.65,fill:{color:r[2]},line:{color:r[2]}});tx(s,r[0],.95+i*2.5,5.58,1.8,.3,18,{bold:true,color:C.background1,align:'center'});if(i<2)arr(s,2.95+i*2.5,5.51,.25);});
 tx(s,'105 + 117 + 124 = 346部\n三个测试队列互不重复',8.5,5.48,4,.65,18,{bold:true,color:C.accent3});
 tx(s,'回顾性探索评价；旧48部测试与Q3重叠，未再次计数。上图只表示流程顺序。',.8,6.4,11.8,.32,17,{color:C.text2});
 note(s,'时间外回测','我没有随机打乱所有周记录做普通八折，而是按时间向后回测。更早的作品用于训练，验证集用来选配方和校准，再预测后来作品。训练和验证的第十二周答案都必须在相应阶段之前已经出现。同一作品不能在同一轮跨组，两个预测起点按作品配对统计。三个季度测试合计346部，没有把重叠的旧48部再次计数。因为这些历史结果已经被看过，结论属于回顾性探索，而不是全新盲测。',40,[2],'从左读训练、验证、测试，最后指346部与探索性限制。');
}
// 11 Metrics with mathematical definitions and meaning.
{
 const s=slide('评价：误差、命中率与不确定性','[2] 点预测评价；[7] 概率预测评价。±0.5阈值固定，不随模型更换；误差单位均为评分点。');
 [['MAE：平均差多少','MAE = mean |ŷ − y|','越小越好；主点预测指标'],['半分命中率：够不够接近','Hit = mean 𝟙(|ŷ − y| ≤ 0.5)','越大越好；贴近用户容忍范围']].forEach((a,i)=>{box(s,a[0],a[1]+'\n\n'+a[2],.8+i*6.25,1.75,5.45,2.3,{size:21});});
 box(s,'DDPM 的概率预测','CRPS：分布是否合理\n覆盖率与宽度：区间是否可靠',.8,4.25,11.7,1.95,{color:C.accent2,size:20});
 tx(s,'平均误差更小，不一定意味着半分命中率更高。',.8,6.33,11.8,.4,20,{bold:true,color:C.accent1});
 note(s,'评价指标','我把所谓准确率改成有明确定义的半分命中率：预测距离真实评分不超过0.5分。同时保留MAE，它表示平均差多少分。两者优化目标不同，所以MAE降低并不保证命中率上升。DDPM再看CRPS、百分之九十区间覆盖率和宽度。区间越宽越容易覆盖，所以三个概率指标要一起解释，不能只选模型有利的指标。',30,[2,7],'先区分平均偏差与是否越过半分界线，再解释概率指标。');
}
// 12 Main results, quarterly line + pooled table.
{
 const s=slide('结果：Transformer降低平均误差，命中优势有限','实验004/report：季度测试346部；TF为验证期选择配方的三种子均值，DDPM为三种子混合分布中位数。');
 tx(s,'第3周起点：三个季度的 MAE',.8,1.45,6.5,.45,22,{bold:true});
 const quarters=['2026Q1','2026Q2','2026Q3'];
 chart(s,p.ChartType.line,['Current_rating','Ensemble_TF','Ensemble_DDPM'].map((m,i)=>({name:['评分延续','Transformer','DDPM'][i],labels:['Q1','Q2','Q3'],values:quarters.map(q=>Number(D.summary.find(r=>r.fold===q&&r.model===m&&r.origin==='3').MAE))})),.7,2.05,6.4,3.7,{valAxisMinVal:.28,valAxisMaxVal:.44,valAxisMajorUnit:.04,showMarker:true,lineDataSymbol:'circle',lineDataSymbolSize:6});
 tx(s,'合计346部：MAE（越小越好）',7.5,1.45,5.1,.45,21,{bold:true});
 table(s,[['方法','第3周','第4周'],...['Current_rating','Ridge_full_history','Ensemble_TF','Ensemble_DDPM'].map((m,i)=>[['评分延续','Ridge','Transformer','DDPM'][i],f(pooled(m,'MAE',3)),f(pooled(m,'MAE',4))])],7.5,2.15,5.0,[2.3,1.35,1.35],18);
 tx(s,'平均误差下降\n6.6% / 5.6%',7.5,5.15,5.0,.9,24,{bold:true,color:C.accent1});
 tx(s,'结论：Transformer降低了平均误差，命中优势仍不稳定。',.8,6.38,11.8,.38,20,{bold:true});
 note(s,'总体效果与稳定性','左图按季度比较第三周起点的MAE，Transformer在三个队列方向都更好；右表汇总346部，第三周误差从0.363降到0.339，第四周从0.306降到0.289，分别下降约6.6%和5.6%。但半分命中率只有第三周数值略高，第四周持平，区间也不支持稳定优势。DDPM的点预测收益更小，第四周对延续的误差差值区间还跨零。所以我得到的结论是指标之间要区分，也不能说所有深度模型都显著获胜。',55,[2,7],'左图只展示第3周起点，右表补第4周；最后看命中率。');
}
// 13 Capacity, fixed-seed curves and fair original ensemble control.
{
 const s=slide('容量对照：更大不一定更好','实验004：96次拟合；左图固定 primary48 / large64 / seed17，曲线仅作诊断；容量表为3种子均值。[8]');
 tx(s,'大模型：训练继续下降，验证开始反弹',.8,1.45,6.6,.45,22,{bold:true});
 chart(s,p.ChartType.line,[{name:'训练MAE',labels:D.curves.map(r=>String(Number(r.epoch)+1)),values:D.curves.map(r=>Number(r.train_MAE))},{name:'验证MAE',labels:D.curves.map(r=>String(Number(r.epoch)+1)),values:D.curves.map(r=>Number(r.validation_MAE))}],.7,2.02,6.4,3.45,{valAxisMinVal:.2,valAxisMaxVal:.65,catAxisLabelFontSize:10,catAxisTitle:'训练轮数',showCatAxisTitle:true});
 table(s,[['容量','参数量','验证MAE'],...D.capacity.slice(0,3).map((r,i)=>[['小8','原32','大64'][i],String(r.parameters),f(r.validation_MAE)])],7.5,2.02,5.0,[1.6,1.7,1.7],19);
 tx(s,'同等集成对照：新配方更省参数，但未证明更准。',.8,6.15,11.8,.58,19,{bold:true});
 note(s,'容量实验与个人判断','我专门检验了是不是模型太大，或者太小。控制其他条件比较小、原、大三个容量，原模型和大模型的验证误差几乎一样，小模型更差。左边固定种子的训练曲线还显示训练改善而验证反弹，这是过拟合线索。组合配方只用2497个参数，原模型9057个，但公平地与原模型同样做三个种子集成后，准确度额外提升并不确定。因此我保留更省参数这个结论，不能把集成收益或某项改动包装成独立创新。',55,[5,8],'先看训练验证背离，再看容量表，最后读同集成控制。');
}
// 14: Actual git history and the decisions it documents.
{
 const s=slide('我做了哪些检验，又改变了哪些判断？','来源：实验分支真实git log；记录说明工程演进，不等同于个人独立编程证明。实现与资料核查有AI工具协助。');
 const rows=[['9837745','12月16日','按时间留出测试作品','避免随机拆分混入未来信息'],['a755a55','12月17日','比较容量、配方与三个种子','大模型未必更好；要补同等对照'],['7e5a130','12月17日','补充统计特征与报告结构','多数评分稳定，强基线必须保留']];
 rows.forEach((r,i)=>{const y=1.85+i*1.3;tx(s,r[0],.85,y,2.0,.4,22,{bold:true,color:C.accent1});tx(s,r[1],.85,y+.48,2.0,.3,16,{color:C.text2});line(s,3.0,y+.1,0,.85,C.accent6);tx(s,r[2],3.4,y,8.7,.42,24,{bold:true});tx(s,r[3],3.4,y+.55,8.7,.4,21);});
 takeaway(s,'我的判断：报告稳定性和失败结果，不用最好的一次代表全部。',6.25);
 note(s,'实验历程与个人思考','这里是实验分支的真实版本历史。十二月十六日先做按时间的一小部分作品留出；十七日继续比较容量、配方和三个随机种子，再补充数据统计。它对应我推动的几个问题：怎样评价才公平，是不是过拟合，复杂模型是否值得。统计分析实际在容量实验后补充，不能把它说成事先选模型的理由。版本记录证明工程过程，不能替代理解；代码与资料查阅有AI协助，我需要解释对照和结论的边界。',55,[2,5,8],'按时间读三个真实提交，每条说明做了什么及为什么。');
}
next('备份：数据、推导与文献');
// 03: Editable native hist + scatter.
{
 const s=slide('备份｜评分的统计特征','实验004/statistics：三个季度测试346部；此页为事后解释性统计，未回填用于调参。相关是跨作品相关。');
 tx(s,'评分变化 Δ = S₁₂ − S₃',.8,1.45,5.8,.45,23,{bold:true});
 chart(s,p.ChartType.bar,[{name:'作品数',labels:D.histogram.labels,values:D.histogram.counts}],.65,2.02,6.1,3.55,{showLegend:false,barDir:'col',gapSize:15,chartColors:['47667C'],catAxisLabelFontSize:10,catAxisLabelRotate:0,showCatName:false,valAxisTitle:'作品数',showValAxisTitle:true});
 tx(s,'第3周与第12周评分',7.15,1.45,5.4,.45,23,{bold:true});
 chart(s,p.ChartType.scatter,[{name:'第3周',values:D.scatter.x},{name:'作品',values:D.scatter.y}],7.05,2.02,5.6,3.55,{showLegend:false,lineSize:0,lineDataSymbol:'circle',lineDataSymbolSize:3,chartColors:['47667C'],catAxisMinVal:1,catAxisMaxVal:10,valAxisMinVal:1,valAxisMaxVal:10,catAxisTitle:'第3周评分',valAxisTitle:'第12周评分',showCatAxisTitle:true,showValAxisTitle:true});
 s.addShape(p.ShapeType.rect,{x:.7,y:5.72,w:6.0,h:.65,fill:{color:'EDF7F6'},line:{color:C.accent1,width:.8}});
 s.addShape(p.ShapeType.rect,{x:7.1,y:5.72,w:5.5,h:.65,fill:{color:'F0F5FA'},line:{color:C.accent3,width:.8}});
 tx(s,'82.7%',.95,5.73,2.1,.62,35,{bold:true,color:C.accent1});tx(s,'评分变化在 ±0.5 分内',3.1,5.91,3.5,.36,17);
 tx(s,'r = 0.887',7.4,5.76,3.6,.59,33,{bold:true,color:C.accent3});
 tx(s,'所以先建立强基线：保持当前评分，再检验模型的修正是否有用。',.8,6.43,11.8,.35,19,{bold:true});
 note(s,'统计规律与基线动机','我先把评分变化定义为第十二周减第三周。左边直方图显示多数作品变化接近零，但也有少数明显变动；第三周到第十二周，82.7%的作品变化没有超过半分。右边每个点是一部作品，两个时点评分的Pearson相关约为0.887。这是不同作品之间的相关，不是单部作品的自相关。统计特征解释了为什么直接延续会很强，也提醒我保留尾部，不能只挑几个好看的预测例子。',0,[1,2],'先指出直方图中心与尾部，再解释右图一个点代表一部作品。');
}
// 16 Cohort, full dictionary and caveats.
{
 const s=slide('备份｜数据口径与完整输入字典','来源：[1] Bangumi Archive；实验004/pool、folds、protocol；训练、验证及测试均按预测时点可用资料约束。');
 table(s,[['筛选层次','作品数','意义'],['候选ID','849','从后续归档发现，存在回顾性选择'],['完整12周数值记录','715','完整记录条件可能排除部分作品'],['共同有效评分条件','616','第3、4、12周评分有效的资料池'],['三个季度独立测试','346','105 + 117 + 124；两个起点不重复计数'] ],.8,1.55,11.7,[3.5,1.35,6.85],18);
 tx(s,'原始10变量：平台评分、有效评分标记、log(评分人数)、投票SD、高分占比、低分占比、\nlog(总收藏)、log(想看)、log(在看)、周龄/4；相对评分配方额外保留当前评分，共11通道。',.8,4.8,11.7,1.0,18);
 tx(s,'边界：归档导出时间近似可用时间；首播日期按首次有效归档固定；缺评分与真实低分区分。',.8,6.1,11.7,.6,18,{bold:true,color:C.accent1});
 note(s,'数据口径与输入字典','849、715、616、346是不同筛选层次，不能互换。616是资料池而非每轮训练集。候选ID从后来归档发现，且要求完整记录，因此存在选择偏差；历史归档时间也只是信息公开时间的近似。这里列出实际使用的十个变量。高低分占比来自观众投票，不是评论情感。没有把当前评论、当前原作评分或未来周评分输入模型。',0,[1]);
}
// 17 Full model results & intervals.
{
 const s=slide('备份｜总体点预测与DDPM概率预测','实验004/report/quarterly_pooled.csv、paired_bootstrap.csv；346部；配对区间按作品重抽样，非训练种子标准差。');
 table(s,[['模型','MAE 3周','MAE 4周','半分命中 3周','半分命中 4周'],...['Current_rating','Ridge_full_history','Original32_ensemble_TF','Ensemble_TF','Ensemble_DDPM'].map((m,i)=>[['评分延续','完整历史Ridge','原32三种子TF','新选配方三种子TF','三种子DDPM'][i],f(pooled(m,'MAE',3)),f(pooled(m,'MAE',4)),pct(pooled(m,'hit_within_0_5',3)),pct(pooled(m,'hit_within_0_5',4))])],.8,1.55,11.7,[3.8,1.6,1.6,2.35,2.35],18);
 tx(s,'TF−延续 MAE差：3周 −0.0239 [−0.0339, −0.0141]；4周 −0.0172 [−0.0279, −0.0068]',.8,5.25,11.7,.45,17);
 tx(s,'DDPM：3周 CRPS 0.258 / 覆盖89.0% / 宽1.185；4周 0.224 / 87.6% / 1.121',.8,5.9,11.7,.45,18,{color:C.accent2,bold:true});
 note(s,'完整汇总与不确定性','所有结果使用同一346部作品。新选配方TF对评分延续的配对MAE区间在两个起点都低于零，但对原32三种子TF的差值区间跨零：第三周约[−0.0075,0.0073]，第四周约[−0.0100,0.0039]。DDPM的第四周对延续MAE区间跨零，不能稳定宣称更好。DDPM的覆盖率接近但未完全达到90%，目前缺少足够强的匹配概率基线，不宣称概率预测最优。',0,[2,7]);
}
// 18 Hyperparameters and v target.
{
 const s=slide('备份｜模型规模、训练目标与失败尝试','实验004/protocol.json、training_diagnostics.csv；[3–6,8] 提供方法动机，未保证本任务有效。');
 table(s,[['配方','宽度','TF参数','DDPM参数','目标与正则'],['small8','8','729','1,233','Huber / ε；dropout 0.1'],['original32','32','9,057','15,681','Huber / ε；dropout 0.1'],['large64','64','34,497','60,033','Huber / ε；dropout 0.1'],['anchored16','16','2,497','4,273','MAE / v；dropout 0.2；WD 0.05']],.8,1.5,11.7,[2.1,1.0,1.6,1.9,5.1],17);
 tx(s,'v参数化：z = ax₀ + bε，v = aε − bx₀；恢复 x̂₀ = az − bv̂（a²+b²=1）',.8,4.8,11.7,.55,20,{bold:true,color:C.accent1});
 tx(s,'共同：1层编码器、4注意力头、FFN=2d；AdamW lr=0.001，batch=64；验证早停。\n96次拟合 = 4配方 × 2家族 × 3种子 × 4批次；GTX1650主训练约7分48秒。',.8,5.55,11.7,.9,18);
 note(s,'模型细节与改进边界','anchored16同时改容量、相对评分、零修正初始化、MAE目标和正则，DDPM另改v参数化，因此需要逐项消融才能归因。v在本项目是噪声与干净标量的线性组合，不等于速度或评分变化量。本项目没有做蒸馏。验证集选择修正系数与分布展宽；附加的半分命中目标策略未得到稳定改进，失败结果保留。GTX1650主训练过程468.49秒，不包含数据准备和所有核查。',0,[3,4,5,6,8]);
}
// 19–20 References, readable and clickable.
for(let page=0;page<2;page++){
 const s=slide(`备份｜参考文献 ${page+1} / 2`,'原始文献与官方资料；具体实验数字来自本项目冻结文件，不来自文献中的数据集结果。');
 D.references.slice(page*4,page*4+4).forEach((r,i)=>{const y=1.55+i*1.22;tx(s,`[${r.id}] ${r.short}`,.8,y,11.7,.4,22,{bold:true,color:C.accent1});tx(s,r.title,.8,y+.45,11.7,.4,17);tx(s,r.url,.8,y+.85,11.7,.25,11,{color:C.text2,hyperlink:{url:r.url}});});
 note(s,'参考文献'+(page+1),'文献用于解释模型原理、简单基线和评价设计。本项目采用的是条件标量DDPM，并非TimeGrad或原始图像DDPM的复现。相对评分的动机来自线性预测参照思想，不把自己的组合配方称为原论文复现。',0,D.references.slice(page*4,page*4+4).map(r=>r.id));
}
async function main(){
 if(notes.length!==20)throw Error('Unexpected slide count');
 const seconds=notes.slice(0,14).reduce((a,n)=>a+n.seconds,0);if(seconds!==555)throw Error('Unexpected talk duration '+seconds);
 await p.writeFile({fileName:OUT});await applyTheme(OUT,T);
 fs.writeFileSync(path.join(ROOT,'data/deck_manifest.json'),JSON.stringify({...manifest,talk_seconds:seconds,slide_count:notes.length},null,2));
 fs.writeFileSync(path.join(ROOT,'docs/逐页讲稿_9分钟版.md'),'# 早期评分能看准后续口碑吗？\n\n14页主讲，口述编排555秒（9分15秒），换页与指图预留约25秒。15—20页为备份，不主动讲。时间需要本人出声排练确认。\n\n'+notes.map(n=>`## 第${n.slide}页：${n.title}${n.seconds?'（'+n.seconds+'秒）':'（备份）'}\n\n${n.text}\n\n指图：${n.cue||'按问题调用。'}\n`).join('\n'));
 console.log(JSON.stringify({output:OUT,slides:notes.length,talk_seconds:seconds,charts:manifest.charts.length}));
}main().catch(e=>{console.error(e);process.exit(1)});
