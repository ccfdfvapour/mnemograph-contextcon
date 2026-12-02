// Continue a seeded desktop session after smoke.js. Uses only the sandbox for mutations.
async (page) => {
  const checks = [];
  const verify = (condition, label) => { if (!condition) throw new Error(label); checks.push(label); };
  await Promise.all([
    page.waitForResponse(r => r.url().includes('/api/state?namespace=sandbox') && r.status() === 200),
    page.getByRole('combobox', {name:'Memory namespace'}).selectOption('sandbox'),
  ]);
  await page.getByRole('button', {name:'Add memory', exact:true}).click();
  await page.getByRole('textbox', {name:'Memory content'}).fill('My favorite color is green.');
  await page.getByRole('checkbox', {name:'Stage without consolidation'}).check();
  await page.getByRole('button', {name:'Save memory', exact:true}).click();
  await page.getByText('pending', {exact:true}).waitFor();
  verify(await page.getByRole('button', {name:'You favorite_color green, active', exact:true}).count() === 0, 'Staging preserves episode before graph consolidation');
  await page.getByRole('button', {name:'Consolidate', exact:true}).click();
  await page.getByRole('button', {name:'You favorite_color green, active', exact:true}).waitFor();
  checks.push('Explicit consolidation creates graph relation');
  await page.getByRole('button', {name:/My favorite color is green\./}).click();
  await page.getByRole('dialog').waitFor();
  verify((await page.getByRole('dialog').innerText()).includes('Recorded at (system time)'), 'Source provenance modal');
  await page.getByRole('button', {name:'Close details', exact:true}).click();
  await page.getByRole('button', {name:/^Forget memory/}).click();
  await page.getByRole('button', {name:'Forget', exact:true}).click();
  await page.getByText('No memories yet. Add an event or load the demo scenario.', {exact:true}).waitFor();
  verify(await page.getByRole('button', {name:'You favorite_color green, active', exact:true}).count() === 0, 'Forget removes source and derived graph');
  await Promise.all([
    page.waitForResponse(r => r.url().includes('/api/state?namespace=demo') && r.status() === 200),
    page.getByRole('combobox', {name:'Memory namespace'}).selectOption('demo'),
  ]);
  await page.getByRole('button', {name:'Benchmarks', exact:true}).click();
  await page.getByRole('button', {name:'Run benchmark', exact:true}).click();
  await page.getByRole('heading', {name:'Retrieval casebook'}).waitFor();
  verify(await page.locator('.benchmark-detail tbody tr').count() === 9, 'Live benchmark renders 9 measured cases');
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', {name:'Export results', exact:true}).click();
  const download = await downloadPromise;
  await download.saveAs('output/playwright/benchmark-export.json');
  checks.push('Benchmark JSON download');
  await page.evaluate(() => window.scrollTo({top:0,behavior:'instant'}));
  await page.screenshot({path:'output/playwright/benchmarks-desktop.png',fullPage:true});
  await page.getByRole('button', {name:'Agent workbench', exact:true}).click();
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('textbox', {name:'Message both agents'}).fill('Where do I live now?');
  await page.getByRole('button', {name:'Send to both agents'}).click();
  await page.locator('.answer.on').filter({hasText:'Kyoto'}).waitFor();
  const dimensions = await page.evaluate(() => ({content:document.documentElement.scrollWidth, viewport:window.innerWidth}));
  verify(dimensions.content <= dimensions.viewport, `Mobile no horizontal overflow (${dimensions.content}/${dimensions.viewport})`);
  await page.evaluate(() => window.scrollTo({top:0,behavior:'instant'}));
  await page.screenshot({path:'output/playwright/workbench-mobile.png',fullPage:true});
  await page.setViewportSize({width:1440,height:1100});
  return {passed:checks};
}
