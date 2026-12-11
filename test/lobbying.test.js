import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

test('lobbying workspace tracks classifications, costs, and annual volunteer hours',async()=>{
 const [client,server]=await Promise.all([readFile(new URL('../public/lobbying.js',import.meta.url),'utf8'),readFile(new URL('../server.js',import.meta.url),'utf8')]);
 for(const label of ['Direct lobbying','Grassroots lobbying','Administrative advocacy','Research'])assert.match(client,new RegExp(label));
 for(const cost of ['printing','advertising','travel','other'])assert.match(client,new RegExp(cost));
 assert.match(client,/Annual organization hours/);
 assert.match(client,/lobbying time recorded here/);
 assert.match(server,/lobbyingAnnual/);
 assert.match(server,/api\\\/lobbying-annual/);
});
