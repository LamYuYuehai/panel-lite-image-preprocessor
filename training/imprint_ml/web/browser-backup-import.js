const labels={
 zh:{title:'导入网页 / GitHub 备份',intro:'选择从 GitHub 取回的 .plbackup 加密包，或网页已解密的 .plreview.json。文件已包含原始照片和人工标注，无需重新圈图。',password:'加密包的备份密码',choose:'选择并导入网页备份',working:'正在后台打开并核对备份…',importing:'正在独立核对原图并导入草稿…',done:'已导入 {n} 个标注；保留 {p} 个已有对象。现在在“标注与复核”中检查，并对所选对象执行“仅确认类型”。随后进入“模型训练”，勾选“使用可靠 Jet / Drain 类别标签”，点击“使用已确认数据重新训练”。',preserved:'已有标注保持原样；同 ID 的新建议保存在待复核建议中。',scope:'导入不会自动确认类别、外轮廓或启动训练。密码只在本次页面内存中使用。',help:'查看跨电脑操作说明',needPassword:'请输入这个加密包的备份密码（至少 12 位）。',failed:'导入未完成：'},
 en:{title:'Import web / GitHub backup',intro:'Choose a .plbackup encrypted file or decrypted .plreview.json. It includes the original photo and manual drafts; no need to redraw.',password:'Backup password for encrypted files',choose:'Choose and import web backup',working:'Opening and verifying the backup in the background…',importing:'Independently checking original pixels and importing drafts…',done:'Imported {n} records; preserved {p} existing objects. Review them under Annotate & Review and use “Confirm class only”. Then open Training, enable reliable Jet / Drain labels and click “Retrain with confirmed data”.',preserved:'Existing annotations are unchanged. Same-ID proposals are retained for review.',scope:'Import does not confirm classes/outer boundaries or start training. The password is used in page memory only.',help:'Cross-computer instructions',needPassword:'Enter this backup password (at least 12 characters).',failed:'Import did not complete: '},
 ja:{title:'Web / GitHub バックアップを取り込む',intro:'.plbackup 暗号化ファイル、または復号済み .plreview.json を選択。元画像と手動注釈を含み、描き直す必要はありません。',password:'暗号化ファイルのパスワード',choose:'Webバックアップを選んで取り込む',working:'バックグラウンドで保存データを検証中…',importing:'元画像の画素を独立検証し、下書きを取り込み中…',done:'{n}件を取り込み、既存{p}件を保持しました。「注釈・確認」で選択対象の「種類のみ確認」を実行後、「学習」で信頼できるJ/Dラベルを有効にし、確定済みデータで再学習してください。',preserved:'既存の注釈は保持され、同じIDの提案は確認待ちとして保存されます。',scope:'取り込みは種類・外縁の確定や学習を自動実行しません。パスワードはページのメモリーでのみ使用。',help:'別PCでの操作手順',needPassword:'12文字以上のバックアップ用パスワードを入力してください。',failed:'取り込み未完了：'}
};
export function mountBrowserBackupImporter(options){
 if(document.getElementById('browserBackupImport'))return;
 const host=document.getElementById('imagesPage');if(!host)return;
 const panel=document.createElement('div');panel.id='browserBackupImport';panel.className='card';
 panel.innerHTML='<h2 data-backup="title"></h2><p class="muted" data-backup="intro"></p><label><span data-backup="password"></span><input id="browserBackupPassword" type="password" minlength="12" autocomplete="new-password"></label><button id="browserBackupChoose" class="primary" data-backup="choose"></button><input id="browserBackupFile" type="file" accept=".plbackup,.json" hidden><p id="browserBackupStatus" role="status"></p><p class="muted" data-backup="scope"></p><a href="https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/calculation.html#home" target="_blank" rel="noopener noreferrer" data-backup="help"></a>';
 const heading=host.querySelector('.page-heading');if(heading)heading.after(panel);else host.prepend(panel);
 const $=id=>document.getElementById(id),lang=()=>options.language().startsWith('zh')?'zh':options.language()==='ja'?'ja':'en';
 const t=(key,args={})=>labels[lang()][key].replace(/\{(\w+)\}/g,(_,k)=>String(args[k]??''));let notice=null,busy=false;
 function show(key,args={},error=false){notice={key,args,error};$('browserBackupStatus').textContent=key==='raw'?t('failed')+args.message:t(key,args);$('browserBackupStatus').className=error?'error':''}
 function language(){panel.querySelectorAll('[data-backup]').forEach(e=>e.textContent=t(e.dataset.backup));if(notice)show(notice.key,notice.args,notice.error)}
 $('browserBackupChoose').onclick=()=>{if(!busy)$('browserBackupFile').click()};
 $('browserBackupFile').onchange=async()=>{
  const file=$('browserBackupFile').files[0];$('browserBackupFile').value='';if(!file||busy)return;busy=true;$('browserBackupChoose').disabled=true;
  let worker;
  try{
   const encrypted=file.name.toLowerCase().endsWith('.plbackup'),password=$('browserBackupPassword').value;
   if(file.size>64*1024*1024)throw Error('Backup exceeds 64 MiB');if(encrypted&&password.length<12)throw Error(t('needPassword'));
   await options.beforeImport();show('working');worker=new Worker('./browser-backup-worker.js');
   const bytes=await file.arrayBuffer();const clear=await new Promise((resolve,reject)=>{worker.onmessage=({data})=>data.error?reject(Error(data.error)):resolve(data.bytes);worker.onerror=()=>reject(Error('Backup reader could not start'));worker.postMessage({bytes,encrypted,password},[bytes])});
   worker.terminate();worker=null;show('importing');const receipt=await options.importPackage(clear);
   show('done',{n:receipt.imported_ids.length,p:receipt.preserved_ids.length});await options.afterImport(receipt);
  }catch(error){show('raw',{message:String(error.message||error)},true)}finally{worker?.terminate();busy=false;$('browserBackupChoose').disabled=false}
 };
 document.addEventListener('change',language);language();
}
