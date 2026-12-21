import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

test('campaign articles can be previewed from the private draft without publishing',async()=>{
 const [script,styles,markdownStyles]=await Promise.all([readFile(new URL('../public/website-page-editor.js',import.meta.url),'utf8'),readFile(new URL('../public/website-page-editor.css',import.meta.url),'utf8'),readFile(new URL('../public/article-preview-markdown.css',import.meta.url),'utf8')]);
 assert.match(script,/data-preview-article/);
 assert.match(script,/function previewArticle\(item\)/);
 assert.match(script,/Private article draft/);
 assert.match(script,/Only visible inside the Hub/);
 assert.match(script,/articleMarkdown\(item\.body\)/);
 assert.match(script,/wpe-markdown-table/);
 assert.match(script,/<blockquote>/);
 assert.match(script,/contentURL/);
 assert.match(script,/png\|jpe\?g\|webp\|gif\|svg/);
 assert.match(script,/Image file is not available/);
 assert.match(script,/Article pictures/);
 assert.match(script,/data-image-library/);
 assert.match(script,/Insert here/);
 assert.match(script,/Repeating schedule/);
 assert.match(script,/Every week/);
 assert.match(script,/Every month/);
 assert.match(script,/Also show this article in Featured/);
 assert.doesNotMatch(script,/Also show this resource in Featured/);
 assert.match(script,/recurrenceWeekday/);
 assert.match(script,/wpe-past-events/);
 assert.match(script,/Past events/);
 assert.match(script,/recurrenceUntil<today/);
 assert.match(script,/api\('\/api\/website-content\/assets'\)/);
 assert.match(styles,/\.wpe-article-preview/);
 assert.match(script,/End of article preview/);
 assert.match(styles,/\.wpe-article-preview\{[^}]*overflow-y:auto/);
 assert.match(styles,/\.wpe-preview-end/);
 assert.match(styles,/\.wpe-image-grid/);
 assert.match(styles,/\.wpe-image-card/);
 assert.match(styles,/\.wpe-past-events/);
 assert.match(markdownStyles,/\.wpe-markdown-table/);
 assert.match(markdownStyles,/blockquote/);
 assert.match(markdownStyles,/\.wpe-missing-image/);
 assert.match(markdownStyles,/box-shadow/);
 assert.match(markdownStyles,/translateY\(-5px\)/);
 assert.match(markdownStyles,/prefers-reduced-motion/);
});

test('article bodies are preserved well beyond the old preview cutoff',async()=>{
 const source=await readFile(new URL('../website-content.js',import.meta.url),'utf8');
 assert.match(source,/body:clean\(value\.body\)\.slice\(0,250000\)/);
 assert.match(source,/featured:value\.featured===true/);
 assert.doesNotMatch(source,/body:clean\(value\.body\)\.slice\(0,30000\)/);
});

test('website editor no longer exposes the retired Google Calendar embed',async()=>{
 const layout=JSON.parse(await readFile(new URL('../public/website-layout.json',import.meta.url),'utf8'));
 assert.equal(layout.pages.flatMap(page=>page.blocks).some(block=>block.kind==='calendar'),false);
 assert.doesNotMatch(JSON.stringify(layout),/google\.com\/calendar|Google Calendar/i);
});
