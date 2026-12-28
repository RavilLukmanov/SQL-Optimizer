// Optional development check on macOS. No dependency for the C# application.
const fs=require('fs');
const root='/Applications/Visual Studio Code.app/Contents/Resources/app/';
const {Parser,Language}=require(root+'node_modules/@vscode/tree-sitter-wasm/wasm/tree-sitter.js');
(async()=>{
 await Parser.init();
 const parser=new Parser();
 parser.setLanguage(await Language.load(root+'extensions/copilot/dist/tree-sitter-c-sharp.wasm'));
 const tree=parser.parse(fs.readFileSync(process.argv[2] || 'windows-v22/Program.cs','utf8'));
 const rootNode=tree.rootNode;
 console.log(rootNode.type,rootNode.hasError, rootNode.descendantsOfType('method_declaration').length);
 if(rootNode.hasError){console.log(rootNode.descendantsOfType('ERROR').map(n=>n.startPosition));process.exitCode=1}
})().catch(e=>{console.error(e);process.exitCode=1});
