// defcheck: statically checks a RimWorld mod's Defs XML against RimWorld reference assemblies
// (e.g. Krafs.Rimworld.Ref) plus the mod's own DLLs, using MetadataLoadContext (nothing is executed).
//
// usage: defcheck --refs <refAssemblyDir> --mod <modDir> [--folder <relPath>]... [--asm <dllPath>]... [--vanilla <dir>]... [--json]
// --vanilla: folders of vanilla/DLC Defs XML (rimmod.py gameref copies them to ~/.cache/rimmod/gameref/<version>/Data);
// with them, ParentName and references to non-mod defNames are checked too.
// exit codes: 0 = no problems, 1 = problems found, 2 = usage/setup error (message on stderr)
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Xml;
using System.Xml.Linq;

const string Usage = "usage: defcheck --refs <refAssemblyDir> --mod <modDir> [--folder <relPath>]... [--asm <dllPath>]... [--vanilla <dir>]... [--json]";

// ---------------------------------------------------------------- arguments
string refArg = null, modArg = null;
var folders = new List<string>();
var asmArgs = new List<string>();
var vanillaDirs = new List<string>();
bool json = false;
for (int i = 0; i < args.Length; i++)
{
    string Next()
    {
        if (i + 1 >= args.Length) throw new ArgumentException($"{args[i]} needs a value");
        return args[++i];
    }
    try
    {
        switch (args[i])
        {
            case "--refs": refArg = Next(); break;
            case "--mod": modArg = Next(); break;
            case "--folder": folders.Add(Next()); break;
            case "--asm": asmArgs.Add(Next()); break;
            case "--vanilla": vanillaDirs.Add(Next()); break;
            case "--json": json = true; break;
            case "-h": case "--help": Console.Error.WriteLine(Usage); return 2;
            default: throw new ArgumentException($"unknown argument '{args[i]}'");
        }
    }
    catch (ArgumentException e) { return Fail(e.Message); }
}
if (refArg == null || modArg == null) return Fail("--refs and --mod are required");
var refDir = Path.GetFullPath(refArg);
var modDir = Path.GetFullPath(modArg);
if (!File.Exists(Path.Combine(refDir, "Assembly-CSharp.dll"))) return Fail($"Assembly-CSharp.dll not found in {refDir}");
if (!Directory.Exists(modDir)) return Fail($"mod directory not found: {modDir}");
var asmPaths = asmArgs.Select(Path.GetFullPath).Distinct().ToList();
foreach (var a in asmPaths) if (!File.Exists(a)) return Fail($"assembly not found: {a}");
foreach (var v in vanillaDirs) if (!Directory.Exists(v)) return Fail($"vanilla defs directory not found: {v}");
bool haveVanilla = vanillaDirs.Count > 0;

// ---------------------------------------------------------------- assembly loading
var paths = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
foreach (var f in Directory.GetFiles(refDir, "*.dll")) paths[Path.GetFileName(f)] = f;
string core;
// 1.6 and older refs are .NET Framework (mscorlib); 1.7 refs need the running .NET's core library.
if (paths.ContainsKey("mscorlib.dll") && !paths.ContainsKey("System.Private.CoreLib.dll")) core = "mscorlib";
else
{
    core = "System.Private.CoreLib";
    foreach (var f in Directory.GetFiles(RuntimeEnvironment.GetRuntimeDirectory(), "*.dll")) paths.TryAdd(Path.GetFileName(f), f);
}
// The mod's DLLs and their neighbours (0Harmony.dll etc.) may be resolved, but the refs win on name clashes.
foreach (var a in asmPaths)
{
    paths.TryAdd(Path.GetFileName(a), a);
    foreach (var f in Directory.GetFiles(Path.GetDirectoryName(a), "*.dll")) paths.TryAdd(Path.GetFileName(f), f);
}

using var mlc = new MetadataLoadContext(new PathAssemblyResolver(paths.Values), core);
Assembly gameAsm;
try { gameAsm = mlc.LoadFromAssemblyPath(Path.Combine(refDir, "Assembly-CSharp.dll")); }
catch (Exception e) { return Fail($"cannot load Assembly-CSharp.dll: {e.Message}"); }

var byName = new Dictionary<string, List<Type>>();
IndexTypes(gameAsm);
foreach (var a in asmPaths)
{
    Assembly m;
    try { m = mlc.LoadFromAssemblyPath(a); }
    catch (Exception e) when (e is FileLoadException or BadImageFormatException or FileNotFoundException)
    {
        if (!json) Console.Error.WriteLine($"defcheck: warning: cannot load {a}: {e.Message}");
        continue;
    }
    IndexTypes(m);
}

void IndexTypes(Assembly a)
{
    Type[] types;
    // Mod DLLs often reference assemblies that are not present (0Harmony.dll, other mods):
    // keep whatever types could be loaded.
    try { types = a.GetTypes(); }
    catch (ReflectionTypeLoadException e) { types = e.Types.Where(t => t != null).ToArray(); }
    catch (FileNotFoundException) { try { types = a.GetExportedTypes(); } catch { types = Array.Empty<Type>(); } }
    foreach (var t in types)
    {
        try
        {
            if (t.IsGenericTypeDefinition) continue;
            foreach (var key in new[] { t.Name, t.FullName })
            {
                if (key == null) continue;
                if (!byName.TryGetValue(key, out var l)) byName[key] = l = new List<Type>();
                if (!l.Contains(t)) l.Add(t);
            }
        }
        catch { }
    }
}

Type defType = gameAsm.GetType("Verse.Def", true);
// RimWorld resolves short type names by searching these namespaces first; mod types come after.
string[] prefNs = { "Verse", "RimWorld", "RimWorld.Planet", "Verse.AI", "Verse.AI.Group", "RimWorld.QuestGen", "Verse.Grammar", "Verse.Sound" };

Type FindType(string name, Type mustBeAssignableTo = null)
{
    name = name.Trim();
    if (!byName.TryGetValue(name, out var c)) return null;
    IEnumerable<Type> cand = c;
    if (mustBeAssignableTo != null)
    {
        var f = c.Where(t => Assignable(mustBeAssignableTo, t)).ToList();
        if (f.Count > 0) cand = f;
    }
    return cand.OrderBy(t => { int i = Array.IndexOf(prefNs, t.Namespace ?? ""); return i < 0 ? 99 : i; })
               .ThenBy(t => t.Assembly == gameAsm ? 0 : 1)
               .ThenBy(t => t.IsNested ? 1 : 0).First();
}

bool Assignable(Type baseT, Type t)
{
    try { return baseT.IsAssignableFrom(t); } catch { return false; }
}

bool IsDef(Type t) => Assignable(defType, t);

Type SafeBase(Type t) { try { return t.BaseType; } catch { return null; } }

// The def "root" is the class directly below Verse.Def (ThingDef, HediffDef, ...). RimWorld keeps one
// defName namespace per root, so a custom subclass of ThingDef satisfies a ThingDef reference.
Type DefRoot(Type t)
{
    if (t == null || t == defType) return defType;
    for (var x = t; x != null; x = SafeBase(x))
    {
        var b = SafeBase(x);
        if (b == null) return t;
        if (b == defType) return x;
    }
    return t;
}

var customCache = new Dictionary<Type, bool>();
// Types with LoadDataFromXmlCustom (StatModifier, ThingDefCountClass, ...) parse their own XML
// (e.g. <statBases><MarketValue>2</MarketValue></statBases>), so their children are not fields.
bool HasCustomLoader(Type t)
{
    if (customCache.TryGetValue(t, out var r)) return r;
    r = false;
    try
    {
        for (var x = t; x != null && !r; x = SafeBase(x))
            r = x.GetMethods(BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly)
                 .Any(m => m.Name == "LoadDataFromXmlCustom");
    }
    catch { }
    return customCache[t] = r;
}

FieldInfo[] DeclaredFields(Type t)
{
    try { return t.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly); }
    catch { return Array.Empty<FieldInfo>(); }
}

FieldInfo FindField(Type t, string name)
{
    for (var x = t; x != null; x = SafeBase(x))
    {
        var fs = DeclaredFields(x);
        foreach (var f in fs) if (f.Name == name) return f;
        // [LoadAlias("oldName")] lets an old XML element name map to a renamed field.
        foreach (var f in fs)
        {
            try
            {
                foreach (var ca in f.CustomAttributes)
                    if (ca.AttributeType.Name == "LoadAliasAttribute" && ca.ConstructorArguments.Count > 0 &&
                        (ca.ConstructorArguments[0].Value as string) == name) return f;
            }
            catch { }
        }
    }
    return null;
}

bool IsLeaf(Type t)
{
    if (t.IsPrimitive || t.IsEnum || t.FullName == "System.String" || t.FullName == "System.Type" || t.FullName == "System.Decimal") return true;
    if (IsDef(t)) return true;
    if (HasCustomLoader(t)) return true;
    return false;
}

Type ListElem(Type t)
{
    if (t.IsArray) return t.GetElementType();
    if (t.IsGenericType)
    {
        var gd = t.GetGenericTypeDefinition().FullName;
        if (gd == "System.Collections.Generic.List`1" || gd == "System.Collections.Generic.HashSet`1" || gd == "System.Collections.Generic.Queue`1")
            return t.GetGenericArguments()[0];
    }
    return null;
}
bool IsDict(Type t) => t.IsGenericType && t.GetGenericTypeDefinition().FullName == "System.Collections.Generic.Dictionary`2";

// For custom-loaded list items like ThingDefCountClass (<costList><Steel>50</Steel></costList>)
// the element name is a def reference; its type is the item's first Def-typed field.
var customRefCache = new Dictionary<Type, Type>();
Type CustomItemDefRef(Type t)
{
    if (customRefCache.TryGetValue(t, out var r)) return r;
    r = null;
    foreach (var f in DeclaredFields(t))
    {
        try { if (IsDef(f.FieldType)) { r = f.FieldType; break; } } catch { }
    }
    return customRefCache[t] = r;
}

// ---------------------------------------------------------------- collect files
var files = new SortedSet<string>(StringComparer.Ordinal);
if (folders.Count > 0)
{
    // Only <folder>/Defs/**/*.xml of the folders RimWorld loads for this version (LoadFolders.xml).
    foreach (var folder in folders)
    {
        var rel = folder.Trim().Trim('/', '\\');
        var dir = Path.Combine(rel.Length == 0 ? modDir : Path.Combine(modDir, rel), "Defs");
        if (Directory.Exists(dir)) foreach (var f in Directory.GetFiles(dir, "*.xml", SearchOption.AllDirectories)) files.Add(f);
    }
}
else
{
    // No folder list: every Defs directory, except build/source trees.
    var skip = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "Source", "bin", "obj" };
    foreach (var dir in Directory.GetDirectories(modDir, "Defs", SearchOption.AllDirectories))
    {
        var segs = Path.GetRelativePath(modDir, dir).Split(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        if (segs.Any(skip.Contains)) continue;
        foreach (var f in Directory.GetFiles(dir, "*.xml", SearchOption.AllDirectories)) files.Add(f);
    }
}

var problems = new List<(string file, int line, string message)>();
int defsChecked = 0;
string curFile = "";
string Rel(string file) => Path.GetRelativePath(modDir, file).Replace('\\', '/');
void Report(XObject node, string msg)
{
    int line = node is IXmlLineInfo li && li.HasLineInfo() ? li.LineNumber : 0;
    problems.Add((Rel(curFile), line, msg));
}

var docs = new List<(string file, XDocument doc)>();
foreach (var file in files)
{
    try { docs.Add((file, XDocument.Load(file, LoadOptions.SetLineInfo))); }
    catch (Exception e) { problems.Add((Rel(file), e is XmlException xe ? xe.LineNumber : 0, $"XML parse error: {e.Message}")); }
}

Type ResolveDefElement(XElement d) => FindType(d.Attribute("Class")?.Value ?? d.Name.LocalName, defType);
bool IsAbstract(XElement d) => string.Equals(d.Attribute("Abstract")?.Value?.Trim(), "true", StringComparison.OrdinalIgnoreCase);

// ---------------------------------------------------------------- pass 1: this mod's own defs
// ownDefs: "<root full name>/<defName>"; ownPrefixes: "Prefix_" of every own defName that has one.
var ownDefs = new HashSet<string>(StringComparer.Ordinal);
var ownDefNames = new HashSet<string>(StringComparer.Ordinal);
var ownPrefixes = new HashSet<string>(StringComparer.Ordinal);
var parentNames = new HashSet<string>(StringComparer.Ordinal); // Name="..." of this mod and vanilla
string Prefix(string s) { int i = s.IndexOf('_'); return i > 0 ? s.Substring(0, i + 1) : null; }
foreach (var (file, doc) in docs)
{
    if (doc.Root?.Name.LocalName != "Defs") continue;
    foreach (var d in doc.Root.Elements())
    {
        if (d.Attribute("Name")?.Value.Trim() is string pname) parentNames.Add(pname);
        if (IsAbstract(d)) continue; // abstract defs need no defName and are never referenced by defName
        var name = d.Element("defName")?.Value.Trim();
        var t = ResolveDefElement(d);
        if (string.IsNullOrEmpty(name) || t == null || !IsDef(t)) continue;
        curFile = file;
        if (!ownDefs.Add(DefRoot(t).FullName + "/" + name)) Report(d, $"duplicate {DefRoot(t).Name} defName '{name}' in this mod");
        ownDefNames.Add(name);
        if (Prefix(name) is string p) ownPrefixes.Add(p);
    }
}

// ---------------------------------------------------------------- vanilla/DLC defs (optional)
var vanillaDefs = new HashSet<string>(StringComparer.Ordinal);
var vanillaDefNames = new HashSet<string>(StringComparer.Ordinal);
foreach (var vdir in vanillaDirs)
    foreach (var f in Directory.GetFiles(vdir, "*.xml", SearchOption.AllDirectories))
    {
        XDocument vd;
        try { vd = XDocument.Load(f); } catch (Exception) { continue; } // vanilla XML is not ours to report
        if (vd.Root?.Name.LocalName != "Defs") continue;
        foreach (var d in vd.Root.Elements())
        {
            if (d.Attribute("Name")?.Value.Trim() is string pname) parentNames.Add(pname);
            var name = d.Element("defName")?.Value.Trim();
            if (string.IsNullOrEmpty(name)) continue;
            vanillaDefNames.Add(name);
            if (ResolveDefElement(d) is Type t && IsDef(t)) vanillaDefs.Add(DefRoot(t).FullName + "/" + name);
        }
    }

// MayRequire / MayRequireAnyOf on the element or an ancestor: the target may legitimately be missing.
bool MayRequire(XElement e) => e.AncestorsAndSelf().Any(a => a.Attribute("MayRequire") != null || a.Attribute("MayRequireAnyOf") != null);
// shortcut: defs RimWorld generates at runtime (not in any XML) are skipped by prefix; add more if false positives show up.
string[] impliedPrefixes = { "Make_", "Meat_", "Corpse_", "Blueprint_", "Frame_", "Minified" };

// A reference with this mod's "Prefix_" must be one of this mod's defs. With --vanilla, any other
// reference must be a vanilla/DLC def; without it, such references are not checked.
void CheckDefRef(XElement node, string value, Type declared)
{
    value = value.Trim();
    if (value.Length == 0) return;
    var root = DefRoot(declared);
    bool Known(HashSet<string> defs, HashSet<string> names) => root == defType ? names.Contains(value) : defs.Contains(root.FullName + "/" + value);
    if (Known(ownDefs, ownDefNames)) return;
    if (Prefix(value) is string p && ownPrefixes.Contains(p))
    {
        Report(node, $"{declared.Name} '{value}' not found among this mod's defs (typo?)");
        return;
    }
    if (!haveVanilla || MayRequire(node) || impliedPrefixes.Any(value.StartsWith) || Known(vanillaDefs, vanillaDefNames)) return;
    Report(node, $"{declared.Name} '{value}' not found in vanilla/DLC defs or this mod (typo, or another mod's def without MayRequire?)");
}

// ---------------------------------------------------------------- pass 2: structural checks
void CheckEnum(XElement el, Type enumType)
{
    if (el.HasElements) { Report(el, $"{enumType.Name} is an enum but <{el.Name.LocalName}> has child elements"); return; }
    var text = el.Value.Trim();
    if (text.Length == 0) return;
    HashSet<string> names;
    try { names = enumType.GetFields(BindingFlags.Public | BindingFlags.Static).Select(f => f.Name).ToHashSet(); }
    catch { return; }
    // [Flags] enums are written comma-separated: <foodType>Fluid, Processed</foodType>
    foreach (var part in text.Split(',', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries))
        if (!names.Contains(part)) Report(el, $"{enumType.Name} value '{part}' not found (in <{el.Name.LocalName}>)");
}

// A mod type whose base/field types live in an assembly that is not available (0Harmony, another mod)
// throws on member access; such subtrees are skipped instead of reported.
bool IsMissingDependency(Exception e) => e is FileNotFoundException or FileLoadException or TypeLoadException or BadImageFormatException;

// el: XML element holding a value of declared type `declared`
void CheckValue(XElement el, Type declared)
{
    try { CheckValueCore(el, declared); }
    catch (Exception e) when (IsMissingDependency(e)) { }
}

void CheckValueCore(XElement el, Type declared)
{
    if (declared == null || declared.IsGenericParameter) return;
    Type t = declared;
    var cls = el.Attribute("Class")?.Value;
    if (cls != null)
    {
        var ct = FindType(cls, declared);
        if (ct == null) { Report(el, $"Class=\"{cls}\" type not found"); return; }
        if (!Assignable(declared, ct) && !declared.IsValueType) Report(el, $"Class=\"{cls}\" is not assignable to {declared.Name}");
        t = ct;
    }
    if (t.IsEnum) { CheckEnum(el, t); return; }
    if (IsDef(t)) { if (!el.HasElements) CheckDefRef(el, el.Value, t); return; }
    if (IsLeaf(t)) return;
    if (IsDict(t)) return;
    var elem = ListElem(t);
    if (elem != null)
    {
        if (HasCustomLoader(elem) && !elem.IsEnum)
        {
            // e.g. <costList><HerbalTea_Leaf>4</HerbalTea_Leaf></costList>: element names are def refs
            if (CustomItemDefRef(elem) is Type refT)
                foreach (var item in el.Elements())
                    if (item.Name.LocalName != "li") CheckDefRef(item, item.Name.LocalName, refT);
            return;
        }
        foreach (var li in el.Elements())
        {
            if (li.Name.LocalName != "li") { Report(li, $"<{li.Name.LocalName}> in list of {elem.Name}: expected <li>"); continue; }
            CheckValue(li, elem);
        }
        return;
    }
    if (!el.HasElements) return; // text value (struct parsed from string, etc.)
    CheckObject(el, t);
}

void CheckObject(XElement el, Type t)
{
    bool custom = HasCustomLoader(t);
    foreach (var child in el.Elements())
    {
        var name = child.Name.LocalName;
        var f = FindField(t, name);
        if (f == null)
        {
            if (!custom) Report(child, $"{t.Name}.{name} not found");
            continue;
        }
        Type ft;
        try { ft = f.FieldType; } catch { continue; }
        CheckValue(child, ft);
    }
}

// ParentName must be a Name="..." of this mod or (with --vanilla) of vanilla/DLC; without --vanilla it
// cannot be verified, since abstract parents exist only in XML.
foreach (var (file, doc) in docs)
{
    curFile = file;
    var root = doc.Root;
    if (root == null || root.Name.LocalName != "Defs") { Report(root ?? (XObject)doc, $"root element must be <Defs> (got <{root?.Name.LocalName}>)"); continue; }
    foreach (var d in root.Elements())
    {
        defsChecked++;
        var tag = d.Name.LocalName;
        var cls = d.Attribute("Class")?.Value;
        Type t = ResolveDefElement(d);
        if (t == null) { Report(d, cls != null ? $"Class=\"{cls}\" type not found" : $"Def type <{tag}> not found"); continue; }
        if (!IsDef(t)) { Report(d, $"<{tag}> ({t.FullName}) is not a Verse.Def subclass"); continue; }
        // A concrete def without ParentName cannot inherit a defName, so it must have one.
        if (!IsAbstract(d) && d.Attribute("ParentName") == null && string.IsNullOrWhiteSpace(d.Element("defName")?.Value))
            Report(d, $"<{tag}> has no defName");
        if (haveVanilla && d.Attribute("ParentName")?.Value.Trim() is string pn && !parentNames.Contains(pn) && !MayRequire(d))
            Report(d, $"ParentName '{pn}' not found in vanilla/DLC defs or this mod");
        try { CheckObject(d, t); }
        catch (Exception e) when (IsMissingDependency(e)) { }
    }
}

// ---------------------------------------------------------------- output
problems.Sort((a, b) => a.file != b.file ? string.CompareOrdinal(a.file, b.file) : a.line.CompareTo(b.line));
if (json)
{
    var result = new
    {
        refs = refDir,
        vanilla = haveVanilla,
        files = files.Count,
        defs = defsChecked,
        problems = problems.Select(p => new { file = p.file, line = p.line, message = p.message }).ToList(),
    };
    Console.WriteLine(JsonSerializer.Serialize(result, new JsonSerializerOptions { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
}
else
{
    foreach (var p in problems) Console.WriteLine($"{p.file}:{p.line}  {p.message}");
    Console.WriteLine($"defcheck: {files.Count} file(s), {defsChecked} def(s), {problems.Count} problem(s)");
}
return problems.Count > 0 ? 1 : 0;

static int Fail(string msg)
{
    Console.Error.WriteLine($"defcheck: {msg}");
    Console.Error.WriteLine(Usage);
    return 2;
}
