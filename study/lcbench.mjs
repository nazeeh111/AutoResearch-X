// LCBenchLite projection. Development uses disjoint task AND configuration sets.
// No test column is decoded by this script during development or search.
import {execFileSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {mkdirSync, readFileSync, readdirSync, writeFileSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import {join, resolve} from 'node:path'
import {gunzipSync} from 'node:zlib'
import assert from 'node:assert/strict'

const [stage, folder = 'work/v2', frozen] = process.argv.slice(2)
const root = resolve(folder), lc = join(root, 'lc'), reader = join(root, 'reader')
const git = (dir, ...args) => execFileSync('git', ['-C', dir, ...args], {encoding: 'utf8'}).trim()
const hash = text => createHash('sha256').update(text).digest('hex')
const order = (a, b) => hash('arx2-dev/' + a) < hash('arx2-dev/' + b) ? -1 : 1
assert(['dev', 'search', 'final'].includes(stage))
const final = stage === 'final'
if (final) {
    const seal = JSON.parse(readFileSync(join(root, 'run', 'freeze.json'), 'utf8'))
    assert.equal(seal.search, frozen)
    assert.equal(hash(readFileSync(join(root, 'run', 'search.jsonl.gz'))), frozen)
}
assert.equal(git(lc, 'rev-parse', 'HEAD'), '42ea3c2f1138920d62a089fefd793490a801233e')
assert.equal(git(reader, 'rev-parse', 'HEAD'), 'ead965f1f6aa388ed557ca078b1808858bba8768')
assert.equal(git(reader, 'status', '--porcelain'), '')
const {parquetReadObjects, asyncBufferFromFile} = await import(pathToFileURL(join(reader, 'src/node.js')))
const all = readdirSync(lc, {withFileTypes: true})
    .filter(f => f.isDirectory() && !f.name.startsWith('.')).map(f => f.name).sort(order)
assert.equal(all.length, 35)
const dev = stage === 'dev', names = dev ? all.slice(0, 8) : all.slice(8)
const ids = Array.from({length: 2000}, (_, i) => i).sort(order).slice(dev ? 0 : 480, dev ? 480 : 2000)
const out = join(root, stage)
mkdirSync(out, {recursive: true})
const path = name => join(out, name)
const cols = final ? ['Train/test_balanced_accuracy', 'Train/val_balanced_accuracy', 'time'] :
    ['Train/val_balanced_accuracy', 'Train/val_accuracy', 'Train/val_cross_entropy', 'time']
const first = final ? 50 : 1, last = stage === 'search' ? 21 : 50
const epochs = last - first + 1
const features = ['batch_size','learning_rate','max_dropout','max_units','momentum','num_layers','weight_decay']
async function read(name, stem, fields) {
    const f = name + '/' + stem + '.parquet.gzip'
    const data = readFileSync(join(lc, f))
    const sha = createHash('sha1').update('blob ' + data.length + '\0').update(data).digest('hex')
    assert.equal(sha, git(lc, 'rev-parse', 'HEAD:' + f))
    const rows = await parquetReadObjects({file: await asyncBufferFromFile(join(lc, f)),
        columns: ['trial', ...fields], compressors: {GZIP: gunzipSync}})
    assert.equal(rows.length, stem === 'config' ? 2000 : 104000)
    return rows
}
// Every trial ID must refer to the same recipe on every task.
const tree = git(lc,'ls-tree','-r','HEAD').split('\n')
const configs = tree.filter(line => line.endsWith('/config.parquet.gzip'))
assert.equal(configs.length, 35)
for (const line of configs) assert.equal(line.split(' ')[2].split('\t')[0],
    'f7a568b6cc8dd89629ed3b141015ba42accbca1d')
const config = await read(names[0], 'config', features)
const inputs = ids.map(i => {
    assert.equal(Number(config[i].trial), i)
    return features.map(f => Number(config[i][f]))
})
const index = {names, ids, features, inputs, columns: cols, epochs}
for (const name of names) {
    const rows = await read(name, 'metrics', ['epoch', ...cols])
    const arr = Buffer.alloc(ids.length * epochs * cols.length * 8)
    let j = 0
    for (const i of ids) for (let e = first; e <= last; e++) {
        const row = rows[52 * i + e]
        assert.equal(Number(row.trial), i)
        assert.equal(Number(row.epoch), e)
        for (const c of cols) arr.writeDoubleLE(row[c] ?? NaN, 8 * j++)
    }
    writeFileSync(path(name + '.bin'), arr)
    console.log(stage, name, hash(arr).slice(0, 12))
}
writeFileSync(path('index.json'), JSON.stringify(index) + '\n')
