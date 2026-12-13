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
 assert.match(styles,/\.wpe-article-preview/);
 assert.match(markdownStyles,/\.wpe-markdown-table/);
 assert.match(markdownStyles,/blockquote/);
 assert.match(markdownStyles,/\.wpe-missing-image/);
 assert.match(markdownStyles,/box-shadow/);
 assert.match(markdownStyles,/translateY\(-5px\)/);
 assert.match(markdownStyles,/prefers-reduced-motion/);
});
