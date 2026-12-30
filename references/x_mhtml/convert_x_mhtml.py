from lxml import html, etree as E
from pathlib import Path
import email,email.policy,io,zipfile,uuid,re
from PIL import Image
from urllib.parse import urlsplit, urljoin
from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
# Offline reference adapter for Blink/Chrome MHTML snapshots of X Articles.
# Install: pip install lxml Pillow
parser=ArgumentParser(description=__doc__ or "Convert a saved X Article MHTML to EPUB (offline prototype).")
parser.add_argument("input",type=Path)
parser.add_argument("output",type=Path)
parser.add_argument("--preview-dir",type=Path,help="Optional sanitized XHTML, CSS and assets directory")
args=parser.parse_args()
raw=args.input.read_bytes()
msg=email.message_from_bytes(raw,policy=email.policy.default)
source_url=str(msg.get('Snapshot-Content-Location',''))
if urlsplit(source_url).hostname not in ('x.com','www.x.com','m.x.com'):
 raise SystemExit('Expected an X Article snapshot')
handle=urlsplit(source_url).path.strip('/').split('/')[0]
author='@'+handle

files={}; images={}; missing=set()
for p in msg.walk():
 if p.get_content_type()=='text/html': src=html.fromstring(p.get_payload(decode=True))
 if p.get_content_type().startswith('image/'):
  im=Image.open(io.BytesIO(p.get_payload(decode=True)));im.load()
  typ=p.get_content_type()
  if typ=='image/webp':
   buf=io.BytesIO();im.convert('RGB').save(buf,'JPEG',quality=95); content=buf.getvalue();ext='jpg'
  else: content=p.get_payload(decode=True);ext='png' if typ=='image/png' else 'jpg'
  images[p.get('Content-Location')]=(content,ext)
a=src.xpath('//*[contains(@class,"x-article-body")]')[0]
title=src.xpath('//h1[@data-article-part="title"]')[0].text_content()
def node(parent,tag,text=None,**attrs):
 el=E.SubElement(parent,tag,attrs);el.text=text;return el
def add_image(parent,img,cls=None):
 url=img.get('src'); alt=img.get('alt','')
 if url not in images:
  missing.add(url);return
 data,ext=images[url]; name='images/'+sha256(url.encode()).hexdigest()[:16]+'.'+ext
 files['EPUB/'+name]=data
 el=node(parent,'img',src=name,alt=alt or 'Article illustration')
 if cls: el.set('class',cls)
 return name
def normalized_url(u):
 return 'https://x.com'+urlsplit(u).path if 'x.com' in urlsplit(u).netloc and '/status/' in urlsplit(u).path else u
def xpath_own(art, query):
 return [x for x in art.xpath(query) if next(iter(x.xpath('ancestor::article[1]')),None) is art]
def plain_inline(parent,x):
 # Preserve actual inline semantics, not presentation classes.
 y=node(parent, x.tag if x.tag in ('p','h2','h3','span','strong','b','em','i','a','code','br') else 'span')
 if x.tag=='a' and x.get('href'):
  href=urljoin(source_url,x.get('href'))
  if urlsplit(href).scheme in ('http','https'): y.set('href',href)
 y.text=x.text
 for c in x:
  z=plain_inline(y,c); z.tail=c.tail
 return y
def quote(parent,art,depth=0):
 card=node(parent,'blockquote',**{'class':'quote nested' if depth else 'quote'})
 head=xpath_own(art,'.//*[contains(@class,"x-middot-group")]')[0]
 name=head.xpath('.//*[contains(@class,"font-semibold") and contains(@class,"truncate")]')[0].text_content()
 handle=head.xpath('.//*[contains(@class,"line-clamp-1")]')[0].text_content()
 date=head.xpath('.//*[contains(@class,"whitespace-nowrap")]')[0].text_content()
 url=art.xpath('../a[contains(@href,"/status/")][1]/@href')
 if not url: url=head.xpath('.//a[contains(@href,"/status/")]/@href')
 if not url: url=art.xpath('../..//a[contains(@class,"absolute inset-0") and contains(@href,"/status/")][1]/@href')
 header=node(card,'p',**{'class':'quote-header'})
 avatar=head.xpath('.//img[contains(@src,"profile_images")]')
 if avatar and avatar[0].get('src') in images: add_image(header,avatar[0],'avatar')
 node(header,'strong',name); node(header,'span',' '+handle+' · '+date)
 if url:
  node(header,'br');node(header,'a','View on X',href=normalized_url(url[0]))
 for t in xpath_own(art,'.//div[contains(@class,"whitespace-pre-wrap")]'):
  text=t.text_content()
  truncated='Mehr anzeigen' in text
  text=text.replace('Mehr anzeigen','').rstrip()
  # Keep newlines and links that were present in source.
  p=node(card,'p',**{'class':'post-text'})
  p.text=t.text
  for c in t:
   if c.tag=='button': continue
   z=plain_inline(p,c); z.tail=c.tail
  if truncated: node(card,'p','[Post excerpt — open on X for the rest.]',**{'class':'excerpt'})
 for t in xpath_own(art,'.//div[contains(@class,"font-article") and (contains(@class,"line-clamp-3") or contains(@class,"line-clamp-2"))]'):
  node(card,'p',t.text_content(),**{'class':'linked-article'})
 for img in xpath_own(art,'.//img'):
  if 'profile_images' not in img.get('src',''):
   f=node(card,'div',**{'class':'figure'})
   if add_image(f,img):
    if 'video_thumb' in img.get('src',''): node(f,'p','Video preview',**{'class':'excerpt'})
 for child in art.xpath('.//article'):
  if child.xpath('ancestor::article[1]')[0] is art: quote(card,child,depth+1)
 return card
def doc(title):
 root=E.Element('html',nsmap={None:'http://www.w3.org/1999/xhtml','epub':'http://www.idpf.org/2007/ops'})
 root.set('{http://www.w3.org/XML/1998/namespace}lang','en')
 h=node(root,'head');node(h,'title',title);node(h,'link',rel='stylesheet',type='text/css',href='style.css')
 return root,node(root,'body')
def serialize(x):return E.tostring(x,encoding='utf-8',xml_declaration=True,pretty_print=False)
root,body=doc(title)
node(body,'h1',title,id='start',**{'class':'book-title'})
node(body,'p',author,**{'class':'byline'})
node(node(body,'p',**{'class':'byline'}),'a','Original article on X',href=source_url)
cover=src.xpath('//img[@alt="Cover-Bild für Artikel"]')
covername=add_image(node(body,'div',**{'class':'figure'}),cover[0]) if cover else None
headings=[('start','Introduction')];code_source=[]
for block in a:
 if block.get('data-article-body-html') is not None:
  for c in block:
   if c.tag=='hr':node(body,'p','· · ·',**{'class':'separator'})
   elif c.tag=='figure':
    for im in c.xpath('.//img'):add_image(node(body,'div',**{'class':'figure'}),im)
   else:
    y=plain_inline(body,c)
    if c.tag=='h2':
     ident='section-'+str(len(headings));y.set('id',ident);headings.append((ident,c.text_content()))
 elif block.get('data-language'):
  pre=block.xpath('.//pre')[0]; text=pre.text_content()
  code_source.append(text)
  wrap=node(body,'div',**{'class':'code-block'})
  node(wrap,'p',block.get('data-language'),**{'class':'language'})
  node(node(wrap,'pre'),'code',text)
 elif block.xpath('.//article'):
  quote(body,block.xpath('.//article')[0])
 else: raise Exception('unknown block')
files['EPUB/article.xhtml']=serialize(root)
css='''body { font-family: serif; line-height: 1.45; margin: 0 0.3em; }
p { margin: 0.65em 0; white-space: pre-wrap; overflow-wrap: break-word; }
h1,h2,h3 { font-family: sans-serif; line-height: 1.25; page-break-after: avoid; margin: 1.2em 0 .45em; }
h1 { font-size: 1.6em; } h2 { font-size: 1.35em; } h3 { font-size: 1.12em; }
.book-title { margin-top: .5em; }
.byline { font-family: sans-serif; font-size: .85em; }
.separator { text-align:center; font-size:1.2em; letter-spacing:.3em; margin:1.25em 0; page-break-after:avoid; }
.figure { text-align:center; margin:1em 0; }
img { max-width:100%; height:auto; }
.quote { margin:1.0em 0; padding:.45em .7em; border-left:3px solid #888; font-size:.94em; }
.quote.nested { margin:.6em 0 .2em; border-left:2px solid #aaa; font-size:.95em; }
.quote-header { font-family:sans-serif; font-size:.85em; margin:0 0 .45em; }
.avatar { width:1.5em; height:1.5em; vertical-align:middle; margin-right:.4em; }
.post-text { white-space:pre-wrap; }
.excerpt,.language { font-size:.8em; font-family:sans-serif; font-style:italic; }
.linked-article { font-weight:bold; }
.code-block { margin:.85em 0; border-top:1px solid #999; border-bottom:1px solid #999; padding:.25em .35em; }
.language { margin:0 0 .3em; }
pre { font-family:monospace; font-size:.78em; line-height:1.35; white-space:pre-wrap; word-wrap:break-word; overflow-wrap:anywhere; margin:.2em 0; }
code { font-family:monospace; }
'''
files['EPUB/style.css']=css.encode()
nav,nb=doc('Contents')
n=node(nb,'nav',id='toc');n.set('{http://www.idpf.org/2007/ops}type','toc')
node(n,'h1','Contents');ol=node(n,'ol')
for ident,label in headings:node(node(ol,'li'),'a',label,href='article.xhtml#'+ident)
files['EPUB/nav.xhtml']=serialize(nav)
uid='urn:uuid:'+str(uuid.uuid4())
opf=E.Element('package',nsmap={None:'http://www.idpf.org/2007/opf','dc':'http://purl.org/dc/elements/1.1/'},version='3.0',attrib={'unique-identifier':'uid'})
meta=node(opf,'metadata')
for tag,val in [('identifier',uid),('title',title),('creator',author),('language','en'),('source',source_url)]:
 x=node(meta,'{http://purl.org/dc/elements/1.1/}'+tag,val)
 if tag=='identifier':x.set('id','uid')
node(meta,'meta',datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),property='dcterms:modified')
manifest=node(opf,'manifest')
for i,name in enumerate(files):
 local=name.removeprefix('EPUB/');typ={'xhtml':'application/xhtml+xml','css':'text/css','png':'image/png','jpg':'image/jpeg'}[local.split('.')[-1]]
 x=node(manifest,'item',id='item'+str(i),href=local,**{'media-type':typ})
 if local=='nav.xhtml':x.set('properties','nav')
 if local==covername:x.set('properties','cover-image');node(meta,'meta',name='cover',content='item'+str(i))
 if local=='article.xhtml': article_id='item'+str(i)
spine=node(opf,'spine');node(spine,'itemref',idref=article_id)
files['EPUB/content.opf']=serialize(opf)
files['META-INF/container.xml']=b'<?xml version="1.0" encoding="UTF-8"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="EPUB/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
output=args.output
output.parent.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(output,'w') as z:
 z.writestr('mimetype','application/epub+zip',compress_type=zipfile.ZIP_STORED)
 for name,content in files.items():z.writestr(name,content,compress_type=zipfile.ZIP_DEFLATED)
# structural tests against source
ns={'x':'http://www.w3.org/1999/xhtml'};result=E.fromstring(files['EPUB/article.xhtml'])
assert result.xpath('//x:pre/x:code/text()',namespaces=ns)==code_source
assert len(result.xpath('//x:p[@class="separator"]',namespaces=ns))==len(a.xpath('.//hr'))
assert len(result.xpath('//x:blockquote',namespaces=ns))==len(a.xpath('.//article'))
assert len(result.xpath('//x:h2',namespaces=ns))==len(a.xpath('.//h2'))
for x in result.xpath('//x:img',namespaces=ns):assert 'EPUB/'+x.get('src') in files
original_text=[c.text_content() for b in a if b.get('data-article-body-html') is not None for c in b if c.tag in ('p','h2','h3')]
rendered_text=[''.join(c.itertext()) for c in result.xpath('//x:body/*[self::x:p or self::x:h2 or self::x:h3][not(@class)]',namespaces=ns)]
assert original_text==rendered_text
with zipfile.ZipFile(output) as z: assert z.testzip() is None

print('Verified:',len(code_source),'exact code blocks;',len(headings)-1,'section headings;',len(a.xpath('.//hr')),'separators;',len(a.xpath('.//article')),'quote cards;',len(result.xpath('//x:img',namespaces=ns)),'image placements;',len([x for x in files if '/images/' in x]),'unique images;', 'missing image URLs',missing, 'bytes',output.stat().st_size)
if args.preview_dir:
 for path,data in files.items():
  if path.startswith('EPUB/'):
   p=args.preview_dir/path.removeprefix('EPUB/');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
