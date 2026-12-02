// Run with: npx --package @playwright/cli playwright-cli -s=mnemo-prod run-code --filename output/playwright/smoke.js
// Open the seeded production workbench in that session first.
async (page) => {
  await page.reload();
  const checks = [];
  const verify = (condition, label) => { if (!condition) throw new Error(label); checks.push(label); };
  await page.getByRole('button', {name:'Where do I live now?', exact:true}).click();
  await page.locator('.answer.on').filter({hasText:'Kyoto'}).waitFor();
  verify((await page.locator('.answer.off').innerText()).includes('Please tell me again'), 'Memory ON/OFF comparison');
  await page.getByRole('button', {name:'New session', exact:true}).click();
  await page.getByRole('textbox', {name:'Message both agents'}).fill('Where do I live now?');
  await page.getByRole('button', {name:'Send to both agents'}).click();
  await page.locator('.answer.on').filter({hasText:'Kyoto'}).waitFor();
  checks.push('Cross-session recall');
  await page.getByRole('checkbox', {name:'Show history'}).uncheck();
  verify(await page.getByRole('button', {name:'You lives_in Lisbon, superseded', exact:true}).count() === 0, 'Hide superseded relations');
  await page.getByRole('checkbox', {name:'Show history'}).check();
  await page.getByRole('button', {name:'You lives_in Lisbon, superseded', exact:true}).click();
  await page.getByRole('button', {name:'Close relation details'}).waitFor();
  verify((await page.locator('.edge-inspector').innerText()).includes('Recorded until'), 'Bi-temporal relation inspector');
  await page.getByRole('button', {name:'Close relation details'}).click();
  const node = page.locator('.graph-node').filter({has: page.locator('title', {hasText:'Kyoto · drag to move'})});
  const before = await node.getAttribute('transform'); const box = await node.boundingBox();
  await page.mouse.move(box.x+box.width/2, box.y+10); await page.mouse.down();
  await page.mouse.move(box.x+box.width/2+25,box.y+35,{steps:5}); await page.mouse.up();
  verify(before !== await node.getAttribute('transform'), 'Graph node dragging');
  await page.getByRole('button', {name:'Zoom in', exact:true}).click();
  verify((await page.locator('.graph-controls').innerText()).includes('115%'), 'Graph zoom');
  await page.getByRole('button', {name:'Reset graph layout'}).click();
  await page.evaluate(() => window.scrollTo({top:0,behavior:'instant'}));
  await page.screenshot({path:'output/playwright/workbench-desktop.png',fullPage:true});
  await page.getByRole('button', {name:'Memory explorer', exact:true}).click();
  await page.getByRole('textbox', {name:'Search persistent memories'}).fill('Where do I live?');
  const snapshot = await (await page.request.get(new URL('/api/graph', page.url()).href)).json();
  const oldCity = snapshot.edges.find(e => e.object === 'Lisbon');
  const midpoint = new Date((Date.parse(oldCity.valid_from)+Date.parse(oldCity.valid_to))/2);
  // Browser-local datetime controls; format inside the browser's own timezone.
  const local = await page.evaluate(iso => {
    const d = new Date(iso), pad = n => String(n).padStart(2,'0');
    return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }, midpoint.toISOString());
  await page.getByRole('textbox', {name:'Fact valid at'}).fill(local);
  await page.getByRole('button', {name:'Recall', exact:true}).click();
  await page.locator('.recall-result').filter({hasText:'Lisbon'}).waitFor();
  checks.push('Valid-time historical recall');
  await page.getByRole('textbox', {name:'System knew at'}).fill('2020-01-01T12:00');
  await page.getByRole('button', {name:'Recall', exact:true}).click();
  await page.getByText('No relevant memories at the selected times.', {exact:true}).waitFor();
  checks.push('Recorded-time historical recall');
  await page.getByRole('button', {name:'Return to present'}).click();
  await page.getByRole('button', {name:'Recall', exact:true}).click();
  await page.locator('.recall-result').filter({hasText:'Kyoto'}).waitFor();
  await page.evaluate(() => window.scrollTo({top:0,behavior:'instant'}));
  await page.screenshot({path:'output/playwright/explorer-desktop.png',fullPage:true});
  return {passed:checks};
}
