# RimWorld Modding リファレンス（生成済みスケルトンに中身を追加するとき用）

この文書は、スキャフォールド済みの Mod に Def・パッチ・C# コード・翻訳を追加する AI 向けの早見表です。
対象は RimWorld 1.7（1.6 = Odyssey、1.5 = Anomaly）。バージョン依存の記述にはその旨を書いてあります。
**迷ったら、ゲームのインストール先にあるバニラの定義 `Data/Core/Defs`（DLC は `Data/<DLC名>/Defs`）を grep して確認すること。** フィールド名や親 Def の名前は、推測で書かずに実物で確かめる。

以下の例では Mod 名を `MyMod`、Def のプレフィックスを `MyMod_`、C# 名前空間を `MyMod`、packageId を `author.mymod` とします。実際の値に置き換えてください。

> **1.7 の実行環境について（重要）**
> RimWorld 1.7 は **.NET 10** 上で動作し、新しいエンジン層「Waylith」を使っている。Unity の API は互換スタブ（UnityStubs）経由で提供される。
> そのため、`UnityEngine.Rect`、`Texture2D`（`ContentFinder` 経由）など RimWorld の API で使う型は引き続き利用できるが、**MonoBehaviour やコルーチンなど Unity 固有の機能が 1.7 で動く前提のコードは書かない**こと。
> C# のターゲットは、1.7 が `net10.0`、1.1〜1.6 が `net472`、1.0 が `net35`（詳細は §8）。

---

## 1. フォルダ構成とロード順

```
MyMod/
├── About/
│   ├── About.xml           # Mod のメタデータ（必須）
│   ├── Preview.png         # Mod 一覧と Steam Workshop のプレビュー画像
│   └── ModIcon.png         # Mod 一覧の小さいアイコン（任意）
├── LoadFolders.xml         # バージョンごとに読み込むフォルダ
├── Common/                 # 全バージョン共通のコンテンツ
│   ├── Defs/
│   ├── Patches/
│   ├── Languages/
│   │   ├── English/Keyed/
│   │   └── Japanese/Keyed/
│   ├── Textures/
│   └── Sounds/
├── 1.7/                    # 1.7 専用のコンテンツ
│   ├── Assemblies/         # ビルドした DLL の出力先
│   ├── Defs/
│   └── Patches/
└── Source/MyMod/MyMod.csproj   # C# ソース（ゲームは読み込まない）
```

### LoadFolders.xml

```xml
<?xml version="1.0" encoding="utf-8"?>
<loadFolders>
  <v1.7>
    <li>/</li>
    <li>Common</li>
    <li>1.7</li>
    <!-- 指定した Mod が有効なときだけ読み込む（カンマ区切りで複数指定可、どれか1つ有効なら読み込む） -->
    <li IfModActive="Ludeon.RimWorld.Biotech">Mods/Biotech</li>
  </v1.7>
</loadFolders>
```

- ゲームは現在のバージョンのタグ（`<v1.7>`）を見て、そこに並んだフォルダだけを読み込む。そのフォルダ内の `Defs/`、`Patches/`、`Languages/`、`Textures/`、`Sounds/`、`Assemblies/` が対象になる。
- 同じ相対パスのファイルが複数のフォルダにある場合は、**リストの後ろにあるフォルダが優先**される。
- 1.6 にも対応したいときは `<v1.6>` ブロックを追加し、`1.6/` フォルダを作る。DLL はゲームのバージョンごとに別々にビルドする（1.6 は net472、1.7 は net10.0 なので、**DLL は使い回せない**）。
- `IfModActive` は、他の Mod 向けの互換パッチを丸ごと分けたいときに便利。ネストしたフォルダ（例: `Mods/Biotech/Patches/`）にも同じサブフォルダ構成を使う。
- DLC の packageId: `Ludeon.RimWorld`（Core）、`Ludeon.RimWorld.Royalty`、`Ludeon.RimWorld.Ideology`、`Ludeon.RimWorld.Biotech`、`Ludeon.RimWorld.Anomaly`、`Ludeon.RimWorld.Odyssey`。

### 何をどこに置くか

| 内容 | 置き場所 |
|---|---|
| どのバージョンでも動く XML Def | `Common/Defs/**/*.xml`（サブフォルダ名は自由） |
| バージョン依存の Def（新 API・新フィールドを使うもの） | `1.7/Defs/` |
| XML パッチ | `Common/Patches/` または `1.7/Patches/` |
| DLL | `1.7/Assemblies/`（**1つのバージョンフォルダにつき1つだけ**） |
| テクスチャ（PNG） | `Common/Textures/` |
| 効果音（ogg/wav） | `Common/Sounds/` |
| 翻訳 | `Common/Languages/<言語フォルダ>/` |

### テクスチャパスのルール

- `texPath` は `Textures/` からの相対パスで書き、**拡張子は付けない**。`Common/Textures/Things/Item/MyMod_Widget.png` を参照するなら `<texPath>Things/Item/MyMod_Widget</texPath>`。
- 大文字・小文字を正確に合わせる（Linux では区別される）。
- `graphicClass` の種類:
  - `Graphic_Single`: 1枚の画像。`texPath` はファイル名を指す。
  - `Graphic_Multi`: 向きごとの画像。`<texPath>Things/Building/MyMod_Bench</texPath>` なら `MyMod_Bench_north.png`、`MyMod_Bench_east.png`、`MyMod_Bench_south.png` を用意する（`_west` は任意で、無ければ east を左右反転して使う）。色マスクには `_north_m` などを使い、`<shaderType>CutoutComplex</shaderType>` を指定する。
  - `Graphic_Random`: `texPath` は**フォルダ**を指す。フォルダ内の画像からランダムに選ばれる。
  - `Graphic_StackCount`: `texPath` は**フォルダ**を指す。スタック数に応じて画像が変わる（バニラの資源アイテムと同じ方式。ファイル名順に少→多）。
- 服の着用時の画像は `wornGraphicPath` で指定し、体型（`_Male`/`_Female`/`_Thin`/`_Hulk`/`_Fat`）と向きの接尾辞を付ける。
- UI 用アイコンは `Textures/UI/...` に置き、C# から `ContentFinder<Texture2D>.Get("UI/MyMod/Icon")` で読み込む（§5 を参照）。

---

## 2. About.xml

```xml
<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
  <name>My Mod</name>
  <author>AuthorName</author>
  <!-- 作者が複数なら author の代わりに: <authors><li>A</li><li>B</li></authors> -->
  <packageId>author.mymod</packageId>
  <url>https://github.com/author/MyMod</url>
  <supportedVersions>
    <li>1.7</li>
  </supportedVersions>
  <description>Mod の説明文。\n改行は \n で書ける。</description>

  <modDependencies>
    <li>
      <packageId>brrainz.harmony</packageId>
      <displayName>Harmony</displayName>
      <steamWorkshopUrl>steam://url/CommunityFilePage/2009463077</steamWorkshopUrl>
      <downloadUrl>https://github.com/pardeike/HarmonyRimWorld/releases/latest</downloadUrl>
    </li>
  </modDependencies>

  <loadAfter>
    <li>brrainz.harmony</li>
    <li>Ludeon.RimWorld</li>
  </loadAfter>
  <loadBefore>
    <!-- <li>some.othermod</li> -->
  </loadBefore>
  <incompatibleWith>
    <!-- <li>some.conflictingmod</li> -->
  </incompatibleWith>

  <!-- 「強制」版。順序が守られていないと Mod 一覧でエラーになる -->
  <!-- <forceLoadAfter><li>...</li></forceLoadAfter> -->
  <!-- <forceLoadBefore><li>...</li></forceLoadBefore> -->

  <!-- バージョン別の依存関係（loadAfterByVersion / loadBeforeByVersion / incompatibleWithByVersion / descriptionsByVersion も同じ形） -->
  <!--
  <modDependenciesByVersion>
    <v1.6>
      <li><packageId>...</packageId><displayName>...</displayName></li>
    </v1.6>
  </modDependenciesByVersion>
  -->

  <!-- 既定では About/ModIcon.png が自動で使われるので、通常は書かなくてよい -->
  <!-- <modIconPath>...</modIconPath> -->
</ModMetaData>
```

### packageId のルール

- `作者名.Mod名` の形にする（例: `author.mymod`）。**ドットを1つ以上含む**こと。使える文字は英数字・ドット・アンダースコアなどで、**スペースは使えない**。
- 比較は大文字小文字を区別しないので、慣例どおり小文字で書くのが安全。
- 世界中の Mod の中で一意である必要がある。`ludeon` で始まる ID は使わない。
- Harmony パッチの ID や設定ファイルの識別子にも、同じ文字列を使うのが慣例。

### その他

- `supportedVersions` に現在のゲームバージョンが無いと、Mod 一覧で「非対応」の警告が出る（読み込み自体はできる）。
- `modDependencies` の依存先が無い・無効だと、Mod 一覧でエラーと入手リンクが表示される。
- **依存先を `modDependencies` に入れても読み込み順は保証されない。** `loadAfter` も必ず書くこと。
- Harmony Mod（`brrainz.harmony`、modVersion 3.0.x 系）は 1.2〜1.7 に対応している。
- Steam Workshop に公開すると、`About/PublishedFileId.txt` が自動で生成される。
- `Preview.png` は横長（例: 640x360 前後）で 1MB 未満が目安。`ModIcon.png` は小さな正方形。

---

## 3. XML Def の基本

### ファイルの骨格

```xml
<?xml version="1.0" encoding="utf-8"?>
<Defs>
  <ThingDef ParentName="ResourceBase">
    <defName>MyMod_Widget</defName>
    ...
  </ThingDef>
</Defs>
```

- ルート要素は必ず `<Defs>`。1つのファイルに種類の違う Def を混在させてよい。ファイル名とサブフォルダ名は自由。
- `defName` は同じ Def 型の中で全 Mod を通じて一意にする。**必ず `MyMod_` を付ける**。使う文字は英数字とアンダースコアにとどめる。
- `label` はバニラの慣例どおり小文字で書く（UI 側で必要に応じて先頭が大文字化される）。
- 他の Def を参照するときは defName をそのまま書く（例: `<li>Steel</li>`）。参照の解決はすべての Def を読み終えた後に行われる。

### 継承（ParentName / Name / Abstract）

```xml
<ThingDef Name="MyMod_GadgetBase" ParentName="ResourceBase" Abstract="True">
  <stackLimit>50</stackLimit>
  <thingCategories><li>Manufactured</li></thingCategories>
</ThingDef>

<ThingDef ParentName="MyMod_GadgetBase">
  <defName>MyMod_GadgetA</defName>
  ...
</ThingDef>
```

- `Name` 属性は継承用の名前で、`defName` とは別物。`Name` もゲーム全体で一意なので、プレフィックスを付ける。
- `Abstract="True"` を付けた Def は実体化されず、テンプレートとしてだけ使われる。
- 子は親の XML とマージされる。単一の値は上書きされ、**リスト（`<li>`）は親の要素に追加**される。親のリストを引き継ぎたくないときは `<comps Inherit="False">` のように書く。
- 親の名前は Mod 間で共有される。他の Mod や DLC の親を使うなら、その Mod を `loadAfter` に入れること。

### よく使うバニラの抽象親（**必ず `Data/Core/Defs` で実在と中身を確認する**）

| 用途 | 親の Name |
|---|---|
| 建物全般 | `BuildingBase` |
| 家具 | `FurnitureBase`、`FurnitureWithQualityBase` |
| 作業台 | `BenchBase` |
| 資源・素材アイテム | `ResourceBase` |
| 近接武器（品質あり） | `BaseMeleeWeapon_Sharp_Quality`、`BaseMeleeWeapon_Blunt_Quality` |
| 銃 | `BaseHumanMakeableGun`、`BaseGun`、弾は `BaseBullet` |
| 薬物 | `MakeableDrugBase`、`DrugBase` |
| 動物の生産物（ミルク・羊毛など） | `OrganicProductBase` |
| 服 | `ApparelMakeableBase`、`ApparelBase` |

### ThingDef: 資源アイテム

```xml
<ThingDef ParentName="ResourceBase">
  <defName>MyMod_Widget</defName>
  <label>widget</label>
  <description>A small mechanical widget.</description>
  <graphicData>
    <texPath>Things/Item/MyMod_Widget</texPath>
    <graphicClass>Graphic_Single</graphicClass>
  </graphicData>
  <stackLimit>75</stackLimit>
  <statBases>
    <MaxHitPoints>100</MaxHitPoints>
    <MarketValue>5</MarketValue>
    <Mass>0.5</Mass>
    <Flammability>0.5</Flammability>
  </statBases>
  <thingCategories>
    <li>Manufactured</li>
  </thingCategories>
  <tradeability>All</tradeability>
</ThingDef>
```

### ThingDef: 建物・家具

```xml
<ThingDef ParentName="FurnitureBase">
  <defName>MyMod_Shelf</defName>
  <label>widget shelf</label>
  <description>A decorative shelf.</description>
  <graphicData>
    <texPath>Things/Building/Furniture/MyMod_Shelf</texPath>
    <graphicClass>Graphic_Multi</graphicClass>
    <drawSize>(2,1)</drawSize>
  </graphicData>
  <size>(2,1)</size>
  <rotatable>true</rotatable>
  <altitudeLayer>Building</altitudeLayer>
  <passability>PassThroughOnly</passability>
  <fillPercent>0.4</fillPercent>
  <pathCost>42</pathCost>
  <stuffCategories>
    <li>Metallic</li>
    <li>Woody</li>
    <li>Stony</li>
  </stuffCategories>
  <costStuffCount>40</costStuffCount>
  <costList>
    <ComponentIndustrial>1</ComponentIndustrial>
  </costList>
  <statBases>
    <MaxHitPoints>120</MaxHitPoints>
    <WorkToBuild>1500</WorkToBuild>
    <Mass>10</Mass>
    <Flammability>1.0</Flammability>
    <Beauty>2</Beauty>
  </statBases>
  <designationCategory>Furniture</designationCategory>
  <researchPrerequisites>
    <li>MyMod_BasicResearch</li>
  </researchPrerequisites>
  <constructionSkillPrerequisite>4</constructionSkillPrerequisite>
  <!-- 電力を消費させる場合:
  <comps>
    <li Class="CompProperties_Power">
      <compClass>CompPowerTrader</compClass>
      <basePowerConsumption>100</basePowerConsumption>
    </li>
    <li Class="CompProperties_Flickable" />
  </comps>
  -->
</ThingDef>
```

- `designationCategory` が無いと建築メニューに表示されない。
- 作業台にする場合は、`thingClass` を `Building_WorkTable` にし、`<inspectorTabs><li>ITab_Bills</li></inspectorTabs>` を加え、さらに WorkGiverDef 側で `fixedBillGiverDefs` に登録する（後述）。

### ThingDef: 近接武器

```xml
<ThingDef ParentName="BaseMeleeWeapon_Sharp_Quality">
  <defName>MyMod_Blade</defName>
  <label>widget blade</label>
  <description>A blade forged with widget technology.</description>
  <graphicData>
    <texPath>Things/Item/Equipment/WeaponMelee/MyMod_Blade</texPath>
    <graphicClass>Graphic_Single</graphicClass>
  </graphicData>
  <techLevel>Medieval</techLevel>
  <costStuffCount>80</costStuffCount>
  <stuffCategories>
    <li>Metallic</li>
  </stuffCategories>
  <statBases>
    <WorkToMake>9000</WorkToMake>
    <Mass>2</Mass>
  </statBases>
  <equippedAngleOffset>-65</equippedAngleOffset>
  <recipeMaker>
    <researchPrerequisite>MyMod_BasicResearch</researchPrerequisite>
    <skillRequirements>
      <Crafting>5</Crafting>
    </skillRequirements>
  </recipeMaker>
  <tools>
    <li>
      <label>handle</label>
      <capacities><li>Blunt</li></capacities>
      <power>9</power>
      <cooldownTime>2</cooldownTime>
    </li>
    <li>
      <label>blade</label>
      <capacities><li>Cut</li></capacities>
      <power>20</power>
      <cooldownTime>2.5</cooldownTime>
    </li>
  </tools>
  <!-- NPC に持たせたい場合は weaponTags を付ける（例: <weaponTags><li>MedievalMeleeAdvanced</li></weaponTags>） -->
</ThingDef>
```

- `recipeMaker` を書くと、作成レシピ（`Make_MyMod_Blade`）が自動で生成される。作業台（`recipeUsers`）は親から引き継がれる。

### RecipeDef

```xml
<RecipeDef>
  <defName>MyMod_Make_Widget</defName>
  <label>make widgets</label>
  <description>Make 5 widgets from steel.</description>
  <jobString>Making widgets.</jobString>
  <workAmount>800</workAmount>
  <workSpeedStat>GeneralLaborSpeed</workSpeedStat>
  <workSkill>Crafting</workSkill>
  <effectWorking>Smith</effectWorking>
  <soundWorking>Recipe_Smith</soundWorking>
  <ingredients>
    <li>
      <filter>
        <thingDefs><li>Steel</li></thingDefs>
      </filter>
      <count>10</count>
    </li>
  </ingredients>
  <fixedIngredientFilter>
    <thingDefs><li>Steel</li></thingDefs>
  </fixedIngredientFilter>
  <products>
    <MyMod_Widget>5</MyMod_Widget>
  </products>
  <recipeUsers>
    <li>TableMachining</li>
  </recipeUsers>
  <researchPrerequisite>MyMod_BasicResearch</researchPrerequisite>
  <skillRequirements>
    <Crafting>4</Crafting>
  </skillRequirements>
</RecipeDef>
```

- `recipeUsers` を使う代わりに、作業台の ThingDef 側に `<recipes><li>MyMod_Make_Widget</li></recipes>` と書いてもよい。バニラの作業台に追加するなら、`recipeUsers` を使えばパッチは不要になる。

### ResearchProjectDef

```xml
<ResearchProjectDef>
  <defName>MyMod_BasicResearch</defName>
  <label>widget engineering</label>
  <description>Learn to make widgets.</description>
  <baseCost>800</baseCost>
  <techLevel>Industrial</techLevel>
  <prerequisites>
    <li>Smithing</li>
  </prerequisites>
  <!-- <requiredResearchBuilding>HiTechResearchBench</requiredResearchBuilding> -->
  <researchViewX>5</researchViewX>
  <researchViewY>3</researchViewY>
</ResearchProjectDef>
```

- `researchViewX/Y` は研究ツリー上の座標。他の項目と重ならない位置を選ぶこと（重なると表示が崩れる）。

### HediffDef

```xml
<HediffDef>
  <defName>MyMod_Energized</defName>
  <label>energized</label>
  <description>Full of widget energy.</description>
  <hediffClass>HediffWithComps</hediffClass>
  <defaultLabelColor>(0.5, 1, 0.5)</defaultLabelColor>
  <isBad>false</isBad>
  <initialSeverity>1</initialSeverity>
  <maxSeverity>1</maxSeverity>
  <comps>
    <li Class="HediffCompProperties_SeverityPerDay">
      <severityPerDay>-1</severityPerDay>
    </li>
  </comps>
  <stages>
    <li>
      <capMods>
        <li>
          <capacity>Moving</capacity>
          <offset>0.1</offset>
        </li>
      </capMods>
      <statOffsets>
        <WorkSpeedGlobal>0.1</WorkSpeedGlobal>
      </statOffsets>
    </li>
  </stages>
</HediffDef>
```

C# から付与するには `pawn.health.AddHediff(MyModDefOf.MyMod_Energized);` を使う。

### TraitDef

```xml
<TraitDef>
  <defName>MyMod_Tinkerer</defName>
  <commonality>0.5</commonality>
  <degreeDatas>
    <li>
      <label>tinkerer</label>
      <description>{PAWN_nameDef} loves to tinker with machines.</description>
      <statOffsets>
        <WorkSpeedGlobal>0.1</WorkSpeedGlobal>
      </statOffsets>
    </li>
  </degreeDatas>
  <conflictingTraits>
    <li>Industriousness</li>
  </conflictingTraits>
</TraitDef>
```

- 段階のある特性（スペクトラム型）は、`degreeDatas` の各 `li` に `<degree>-1</degree>` などを書く。
- C# からの判定: `pawn.story.traits.HasTrait(MyModDefOf.MyMod_Tinkerer)`。
- `skillGains` などの書式はバージョンによって変わったことがある。使うときはバニラの TraitDef を見て確認する。

### ThoughtDef

```xml
<!-- 記憶型（イベントで付与し、一定日数で消える） -->
<ThoughtDef>
  <defName>MyMod_UsedWidget</defName>
  <thoughtClass>Thought_Memory</thoughtClass>
  <durationDays>2</durationDays>
  <stackLimit>3</stackLimit>
  <stackedEffectMultiplier>0.5</stackedEffectMultiplier>
  <stages>
    <li>
      <label>used a widget</label>
      <description>That widget was fun.</description>
      <baseMoodEffect>5</baseMoodEffect>
    </li>
  </stages>
</ThoughtDef>

<!-- 状況型（条件を満たしている間ずっと有効） -->
<ThoughtDef>
  <defName>MyMod_NearWidgets</defName>
  <workerClass>MyMod.ThoughtWorker_NearWidgets</workerClass>
  <requiredTraits><li>MyMod_Tinkerer</li></requiredTraits>
  <stages>
    <li>
      <label>near widgets</label>
      <description>I love being around widgets.</description>
      <baseMoodEffect>3</baseMoodEffect>
    </li>
  </stages>
</ThoughtDef>
```

```csharp
// 記憶の付与
pawn.needs?.mood?.thoughts?.memories?.TryGainMemory(MyModDefOf.MyMod_UsedWidget);

// 状況型のワーカー
public class ThoughtWorker_NearWidgets : ThoughtWorker
{
    protected override ThoughtState CurrentStateInternal(Pawn p)
    {
        if (!p.Spawned) return ThoughtState.Inactive;
        return ThoughtState.ActiveAtStage(0);
    }
}
```

### JobDef と JobDriver

```xml
<JobDef>
  <defName>MyMod_UseWidget</defName>
  <driverClass>MyMod.JobDriver_UseWidget</driverClass>
  <reportString>using TargetA.</reportString>
  <casualInterruptible>false</casualInterruptible>
</JobDef>
```

```csharp
public class JobDriver_UseWidget : JobDriver
{
    private const TargetIndex WidgetInd = TargetIndex.A;

    public override bool TryMakePreToilReservations(bool errorOnFailed)
        => pawn.Reserve(job.GetTarget(WidgetInd), job, 1, -1, null, errorOnFailed);

    protected override IEnumerable<Toil> MakeNewToils()
    {
        this.FailOnDespawnedNullOrForbidden(WidgetInd);
        yield return Toils_Goto.GotoThing(WidgetInd, PathEndMode.Touch);
        yield return Toils_General.Wait(120).WithProgressBarToilDelay(WidgetInd);
        Toil use = ToilMaker.MakeToil("UseWidget"); // ToilMaker は 1.4 以降
        use.initAction = () =>
        {
            pawn.needs?.mood?.thoughts?.memories?.TryGainMemory(MyModDefOf.MyMod_UsedWidget);
        };
        use.defaultCompleteMode = ToilCompleteMode.Instant;
        yield return use;
    }
}

// ジョブを命令として発行する例
pawn.jobs.TryTakeOrderedJob(JobMaker.MakeJob(MyModDefOf.MyMod_UseWidget, target), JobTag.Misc);
```

### WorkGiverDef

```xml
<!-- 独自の作業台で請求書（Bill）を処理させる -->
<WorkGiverDef>
  <defName>MyMod_DoBillsWidgetBench</defName>
  <label>craft at widget bench</label>
  <giverClass>WorkGiver_DoBill</giverClass>
  <workType>Crafting</workType>
  <priorityInType>50</priorityInType>
  <fixedBillGiverDefs>
    <li>MyMod_WidgetBench</li>
  </fixedBillGiverDefs>
  <verb>craft</verb>
  <gerund>crafting at</gerund>
  <requiredCapacities>
    <li>Manipulation</li>
  </requiredCapacities>
</WorkGiverDef>
```

- 独自の作業を割り当てたい場合は、`WorkGiver_Scanner` を継承して `PotentialWorkThingsGlobal`、`HasJobOnThing`、`JobOnThing` をオーバーライドし、`giverClass` に指定する。

---

## 4. PatchOperation（XML パッチ）

`Patches/*.xml` にあるパッチは、すべての Def の XML を1つに統合したドキュメントに対して、**継承の解決より前に**適用される。

```xml
<?xml version="1.0" encoding="utf-8"?>
<Patch>
  <!-- Add: 一致したノードの子として value を追加（order: Append(既定)/Prepend） -->
  <Operation Class="PatchOperationAdd">
    <xpath>Defs/ThingDef[defName="Steel"]/statBases</xpath>
    <value>
      <Beauty>1</Beauty>
    </value>
  </Operation>

  <!-- Insert: 一致したノードの兄弟として挿入（order: Prepend(既定)=前 / Append=後） -->
  <Operation Class="PatchOperationInsert">
    <xpath>Defs/RecipeDef[defName="Make_ComponentIndustrial"]/workAmount</xpath>
    <order>Append</order>
    <value>
      <workSkillLearnFactor>2</workSkillLearnFactor>
    </value>
  </Operation>

  <!-- Remove -->
  <Operation Class="PatchOperationRemove">
    <xpath>Defs/ThingDef[defName="Steel"]/statBases/Beauty</xpath>
  </Operation>

  <!-- Replace: 一致したノードを value で丸ごと置き換える -->
  <Operation Class="PatchOperationReplace">
    <xpath>Defs/ThingDef[defName="Steel"]/stackLimit</xpath>
    <value>
      <stackLimit>150</stackLimit>
    </value>
  </Operation>

  <!-- AttributeSet（AttributeAdd / AttributeRemove もある） -->
  <Operation Class="PatchOperationAttributeSet">
    <xpath>Defs/ThingDef[defName="MyMod_Widget"]</xpath>
    <attribute>ParentName</attribute>
    <value>ResourceBase</value>
  </Operation>

  <!-- Conditional: ノードがあれば match、無ければ nomatch を実行 -->
  <Operation Class="PatchOperationConditional">
    <xpath>Defs/ThingDef[defName="Steel"]/comps</xpath>
    <nomatch Class="PatchOperationAdd">
      <xpath>Defs/ThingDef[defName="Steel"]</xpath>
      <value><comps /></value>
    </nomatch>
  </Operation>

  <!-- Sequence: 順番に実行し、どれか1つが失敗するとそこで止まる -->
  <Operation Class="PatchOperationSequence">
    <operations>
      <li Class="PatchOperationAdd">
        <xpath>Defs/ThingDef[defName="Steel"]/comps</xpath>
        <value>
          <li Class="MyMod.CompProperties_WidgetGlow">
            <radius>3</radius>
          </li>
        </value>
      </li>
    </operations>
  </Operation>

  <!-- FindMod: 指定した Mod が有効なときだけ実行（指定するのは About.xml の <name>。packageId ではない） -->
  <Operation Class="PatchOperationFindMod">
    <mods>
      <li>Some Other Mod</li>
    </mods>
    <match Class="PatchOperationSequence">
      <operations>
        <li Class="PatchOperationReplace">
          <xpath>Defs/ThingDef[defName="SomeOther_Thing"]/statBases/MarketValue</xpath>
          <value><MarketValue>50</MarketValue></value>
        </li>
      </operations>
    </match>
  </Operation>

  <!-- DefModExtension を追加（modExtensions ノードが無ければ作られる） -->
  <Operation Class="PatchOperationAddModExtension">
    <xpath>Defs/ThingDef[defName="Steel"]</xpath>
    <value>
      <li Class="MyMod.WidgetExtension">
        <bonus>2</bonus>
      </li>
    </value>
  </Operation>
</Patch>
```

### XPath のコツ

- 基本形は `Defs/ThingDef[defName="X"]/フィールド`。先頭に `/` を付けた `/Defs/...` でも動く。
- 複数指定: `Defs/ThingDef[defName="A" or defName="B"]/statBases`
- 部分一致: `Defs/ThingDef[contains(defName, "Gun_")]`
- 抽象親を対象にする: `Defs/ThingDef[@Name="BaseHumanMakeableGun"]/statBases`（その親を継承するすべての Def に反映される）
- **継承前に適用される**ため、親から引き継ぐはずのフィールドは子のノードに存在しない。子に `Replace` しようとしても一致しないので、`Add` を使うか、`Conditional` で分岐させる。
- `<success>` は `Normal`（既定）、`Always`（失敗してもエラーにしない）、`Invert`、`Never`。任意の互換パッチには `Always` が便利だが、乱用すると問題が見えなくなる。
- 一致件数が0件だとパッチは「失敗」となり、ログにエラーが出る。

### MayRequire / MayRequireAnyOf

DLC や他の Mod が無いときに、要素を丸ごと無視させるための属性。

```xml
<!-- Def 全体 -->
<ThingDef ParentName="ResourceBase" MayRequire="Ludeon.RimWorld.Biotech">
  ...
</ThingDef>

<!-- リストの要素 -->
<researchPrerequisites>
  <li MayRequire="Ludeon.RimWorld.Ideology">MyMod_IdeoResearch</li>
</researchPrerequisites>

<!-- どれか1つでも有効なら読み込む（1.4 以降） -->
<li MayRequireAnyOf="Ludeon.RimWorld.Biotech,Ludeon.RimWorld.Anomaly">...</li>
```

- パッチ（Operation）の条件分けは、`PatchOperationFindMod` を使うか、LoadFolders.xml の `IfModActive` でフォルダごと分けるのが確実。

---

## 5. C# の基本

Krafs.Rimworld.Ref がゲームの参照アセンブリ（`Assembly-CSharp` など）を提供する。主な名前空間は `Verse`、`RimWorld`、`Verse.AI`、`UnityEngine`（`Rect`、`Texture2D`、`Color` など、1.7 ではスタブ経由で提供）、`HarmonyLib`。
バニラの実装を確かめたいときは、ゲームの `Assembly-CSharp.dll` を ILSpy などで逆コンパイルして読む（DLL の配置場所はバージョンやエンジンによって異なるので、インストール先を検索すること）。

**1.7 の注意:**
- 1.7（.NET 10）では、.NET BCL の private メンバーを publicize して参照することはできない。必要なら、リフレクション（`AccessTools`）か `UnsafeAccessor` を使う。
- MonoBehaviour、コルーチン、Unity のライフサイクルコールバックに頼る設計は避ける。処理は Tick 系（`GameComponent`、`MapComponent`、`ThingComp`）か、UI の描画メソッドで行う。

この文書の C# コード例（§5・§6 の全ブロック。Mod/ModSettings/Listing_Standard、StaticConstructorOnStartup、DefOf、ThingComp と Gizmo、Map/GameComponent、DefModExtension、Scribe、JobDriver、ThoughtWorker、`Pawn.GetGizmos`・`Thing.TakeDamage`・`Game.FinalizeInit` への Harmony パッチ）は、RimWorld 1.7（net10.0）と 1.6（net472）の参照アセンブリ（Krafs.Rimworld.Ref）でコンパイルできることを確認済み。ここにない API を使うときは、ビルドしてシグネチャを確かめること。

### Mod クラスと設定

```csharp
using HarmonyLib;
using UnityEngine;
using Verse;

namespace MyMod
{
    public class MyModSettings : ModSettings
    {
        public bool enableFeature = true;
        public float multiplier = 1f;

        public override void ExposeData()
        {
            base.ExposeData();
            Scribe_Values.Look(ref enableFeature, "enableFeature", true);
            Scribe_Values.Look(ref multiplier, "multiplier", 1f);
        }
    }

    public class MyModMod : Mod
    {
        public static MyModSettings Settings;

        public MyModMod(ModContentPack content) : base(content)
        {
            Settings = GetSettings<MyModSettings>();
            new Harmony("author.mymod").PatchAll();
            // 注意: ここでは Def はまだ読み込まれていない（DefOf も使えない）
        }

        public override void DoSettingsWindowContents(Rect inRect)
        {
            var listing = new Listing_Standard();
            listing.Begin(inRect);
            listing.CheckboxLabeled("MyMod_EnableFeature".Translate(), ref Settings.enableFeature,
                "MyMod_EnableFeatureDesc".Translate());
            listing.Gap();
            listing.Label("MyMod_Multiplier".Translate(Settings.multiplier.ToString("0.00")));
            Settings.multiplier = listing.Slider(Settings.multiplier, 0.1f, 5f);
            if (listing.ButtonText("MyMod_Reset".Translate()))
            {
                Settings.enableFeature = true;
                Settings.multiplier = 1f;
            }
            listing.End();
        }

        public override string SettingsCategory() => "My Mod";
    }
}
```

設定は、ウィンドウを閉じたときに自動で保存される（保存先は設定フォルダの `Config/` 以下）。

### [StaticConstructorOnStartup]

```csharp
[StaticConstructorOnStartup]
public static class MyModStartup
{
    static MyModStartup()
    {
        // すべての Def が読み込まれた後、メインスレッドで1回だけ実行される
        Log.Message("[MyMod] loaded");
    }
}

[StaticConstructorOnStartup]
public static class MyModTextures
{
    // テクスチャの読み込みは、必ずこのような StaticConstructorOnStartup クラスで行う（メインスレッドが必要なため）
    public static readonly Texture2D ActivateIcon = ContentFinder<Texture2D>.Get("UI/MyMod/Activate");
}
```

### DefOf

```csharp
[DefOf]
public static class MyModDefOf
{
    public static ThingDef MyMod_Widget;
    public static HediffDef MyMod_Energized;
    public static ThoughtDef MyMod_UsedWidget;
    public static JobDef MyMod_UseWidget;
    public static TraitDef MyMod_Tinkerer;

    [MayRequireBiotech] // DLC 依存のフィールド（MayRequire("packageId") も使える）
    public static ThingDef MyMod_BiotechThing;

    static MyModDefOf()
    {
        DefOfHelper.EnsureInitializedInCtor(typeof(MyModDefOf));
    }
}
```

フィールド名は defName と完全に一致させる。一致する Def が無いと、起動時にエラーが出る。

### ThingComp と CompProperties

```csharp
public class CompProperties_WidgetGlow : CompProperties
{
    public float radius = 5f;   // XML の <radius> と対応する

    public CompProperties_WidgetGlow()
    {
        compClass = typeof(CompWidgetGlow);
    }
}

public class CompWidgetGlow : ThingComp
{
    private int counter;

    public CompProperties_WidgetGlow Props => (CompProperties_WidgetGlow)props;

    public override void CompTick()      // ThingDef 側で <tickerType>Normal</tickerType> が必要
    {
        base.CompTick();
        counter++;
    }

    public override void PostExposeData()
    {
        base.PostExposeData();
        Scribe_Values.Look(ref counter, "counter", 0);
    }

    public override string CompInspectStringExtra() => "MyMod_GlowRadius".Translate(Props.radius);

    public override IEnumerable<Gizmo> CompGetGizmosExtra()
    {
        foreach (var g in base.CompGetGizmosExtra()) yield return g;
        yield return new Command_Action
        {
            defaultLabel = "MyMod_Activate".Translate(),
            defaultDesc = "MyMod_ActivateDesc".Translate(),
            icon = MyModTextures.ActivateIcon,
            action = () => Messages.Message("MyMod_Activated".Translate(), parent, MessageTypeDefOf.PositiveEvent)
        };
    }
}
```

```xml
<ThingDef ParentName="BuildingBase">
  ...
  <thingClass>ThingWithComps</thingClass>  <!-- comps を使うなら ThingWithComps 系にする（Building は継承済み） -->
  <tickerType>Normal</tickerType>
  <comps>
    <li Class="MyMod.CompProperties_WidgetGlow">
      <radius>8</radius>
    </li>
  </comps>
</ThingDef>
```

- XML の `Class=""` や `thingClass`、`workerClass`、`driverClass` に自作クラスを書くときは、**必ず名前空間付き**（`MyMod.ClassName`）にする。
- Hediff には `HediffComp` と `HediffCompProperties` を、同じ形で使う。
- 1.6 でティック処理の API が一部変わった（例: HediffComp の `CompPostTick` から `CompPostTickInterval` への移行、`Thing.Tick` の protected 化など）。1.5 以前のチュートリアルのコードは、そのままではコンパイルできないことがある。オーバーライドするときは、参照アセンブリでシグネチャを確認すること。

### MapComponent / GameComponent / WorldComponent

```csharp
public class MyModMapComponent : MapComponent
{
    public int widgetCount;
    public MyModMapComponent(Map map) : base(map) { }   // このコンストラクタは必須
    public override void MapComponentTick() { }
    public override void ExposeData()
    {
        base.ExposeData();
        Scribe_Values.Look(ref widgetCount, "widgetCount", 0);
    }
}

public class MyModGameComponent : GameComponent
{
    public MyModGameComponent(Game game) { }            // このコンストラクタは必須
    public override void GameComponentTick() { }
    public override void ExposeData() { base.ExposeData(); }
}

// 取得方法（どちらも自動で生成されるので、登録は不要）
var mc = map.GetComponent<MyModMapComponent>();
var gc = Current.Game.GetComponent<MyModGameComponent>();
```

`WorldComponent` も同じ形で、コンストラクタは `(World world) : base(world)`。

### DefModExtension

```csharp
public class WidgetExtension : DefModExtension
{
    public float bonus = 1f;
}

// 使い方
var ext = thing.def.GetModExtension<WidgetExtension>();
if (ext != null) { /* ext.bonus */ }
bool has = thing.def.HasModExtension<WidgetExtension>();
```

```xml
<modExtensions>
  <li Class="MyMod.WidgetExtension">
    <bonus>2</bonus>
  </li>
</modExtensions>
```

既存の Def に独自データを付けるときは、サブクラス化するより DefModExtension を使うほうが、他の Mod との互換性を保ちやすい。

### セーブ（ExposeData / Scribe）

```csharp
public override void ExposeData()
{
    base.ExposeData();
    Scribe_Values.Look(ref count, "count", 0);                 // int/float/bool/string/enum など
    Scribe_Defs.Look(ref someDef, "someDef");                  // Def への参照
    Scribe_References.Look(ref targetPawn, "targetPawn");      // マップ上の Thing/Pawn への参照
    Scribe_Deep.Look(ref data, "data");                        // IExposable を丸ごと保存
    Scribe_Collections.Look(ref list, "list", LookMode.Value); // Deep / Reference / Def も指定できる
    if (Scribe.mode == LoadSaveMode.PostLoadInit && list == null)
        list = new List<int>();                                // 古いセーブとの互換対策
}
```

- 参照（Reference）とディープ保存（Deep）を取り違えると、ロード時に物が重複したり null になったりする。保存の「所有者」だけが Deep で保存すること。

### ログと翻訳

```csharp
Log.Message("[MyMod] info");
Log.Warning("[MyMod] warn");
Log.Error("[MyMod] error");
Log.ErrorOnce("[MyMod] once", 0x1234ABCD);   // 同じキーなら1回だけ表示される

string s = "MyMod_Key".Translate();                         // TaggedString。string に暗黙変換される
string t = "MyMod_KeyWithArg".Translate(pawn.LabelShort);   // {0}
string u = "MyMod_KeyNamed".Translate(pawn.Named("PAWN"));  // {PAWN_labelShort} など
Messages.Message("MyMod_Done".Translate(), MessageTypeDefOf.PositiveEvent);
```

---

## 6. Harmony

- NuGet の `Lib.Harmony`（2.4.x）は**コンパイル時の参照のみ**にする（`ExcludeAssets="runtime"`）。実行時は Harmony Mod（`brrainz.harmony`、1.2〜1.7 に対応）が提供する。
- About.xml に `modDependencies`（`brrainz.harmony`）と `loadAfter`（`brrainz.harmony`）の両方を書く。
- `new Harmony("author.mymod").PatchAll();` を Mod のコンストラクタで呼ぶ（または `[StaticConstructorOnStartup]` から呼ぶ）。

```csharp
using HarmonyLib;

// 1.7 / 1.6 でコンパイルできることを確認済みの最小例: ゲーム開始時（新規・ロードとも）に処理を差し込む
[HarmonyPatch(typeof(Game), nameof(Game.FinalizeInit))]
public static class Patch_Game_FinalizeInit
{
    public static void Postfix()
    {
        Log.Message("[MyMod] game initialized");
    }
}

// Postfix: 戻り値を書き換える（対象メソッドのシグネチャは、使うバージョンの参照アセンブリで確認すること）
[HarmonyPatch(typeof(Pawn), nameof(Pawn.GetGizmos))]
public static class Patch_Pawn_GetGizmos
{
    public static IEnumerable<Gizmo> Postfix(IEnumerable<Gizmo> __result, Pawn __instance)
    {
        foreach (var g in __result) yield return g;
        if (__instance.IsColonistPlayerControlled && MyModMod.Settings.enableFeature)
        {
            yield return new Command_Action { defaultLabel = "MyMod_Activate".Translate(), action = () => { } };
        }
    }
}

// Prefix: 引数を書き換える。false を返すと元のメソッド（と後続の Prefix）がスキップされる
[HarmonyPatch(typeof(Thing), nameof(Thing.TakeDamage))]
public static class Patch_Thing_TakeDamage
{
    public static bool Prefix(Thing __instance, ref DamageInfo dinfo)
    {
        if (__instance.def == MyModDefOf.MyMod_Widget)
            dinfo.SetAmount(dinfo.Amount * 0.5f);
        return true;   // 元の処理も実行させる
    }
}
```

### パラメータ名の規約

| 名前 | 意味 |
|---|---|
| `__instance` | 対象メソッドの `this`（静的メソッドには無い） |
| `__result` | 戻り値。Postfix で `ref T __result` にすると書き換えられる |
| `__state` | Prefix から Postfix に値を渡す（両方で同じ型にする） |
| `___fieldName`（アンダースコア3つ） | private フィールドへのアクセス。書き換えるなら `ref` を付ける |
| 元のメソッドの引数名 | その名前のまま受け取る。`ref` を付ければ書き換えられる |

- オーバーロードは型を指定して区別する: `[HarmonyPatch(typeof(X), "Method", new[] { typeof(int), typeof(string) })]`
- プロパティ: `[HarmonyPatch(typeof(X), nameof(X.Prop), MethodType.Getter)]`
- private メソッドは文字列で指定する: `[HarmonyPatch(typeof(X), "PrivateMethod")]`。リフレクションには `AccessTools.Method` や `AccessTools.Field` を使う。
- Transpiler: `static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)`。IL を書き換えるので壊れやすい。最後の手段にとどめる。

### ベストプラクティス

1. **まず Postfix を使う。** Prefix で `return false` にするとほかの Mod のパッチが動かなくなるため、どうしても必要なときに限る。
2. パッチの範囲は最小限にし、頻繁に呼ばれるメソッド（Tick、描画、StatWorker など）では軽い処理にとどめる。
3. パッチの対象が存在しないとき（バージョン違いなど）は `PatchAll` が例外を投げる。対象が任意なら、`TargetMethod()` と `Prepare()` で条件付きにする。
4. XML でできることは、XML（Def・パッチ・DefModExtension）でやる。Harmony は C# でしか実現できない挙動の変更にだけ使う。

---

## 7. 翻訳

```
Common/Languages/
├── English/
│   ├── Keyed/MyMod_Keys.xml
│   └── DefInjected/ThingDef/MyMod_Things.xml   # 通常は不要（英語は Def 本体に書くため）
└── Japanese/
    ├── Keyed/MyMod_Keys.xml
    ├── DefInjected/
    │   ├── ThingDef/MyMod_Things.xml
    │   ├── HediffDef/MyMod_Hediffs.xml
    │   ├── TraitDef/MyMod_Traits.xml
    │   └── ...
    └── Strings/                                  # 名前リストなどのテキストファイル（必要な場合のみ）
```

- 言語フォルダ名は `English`、`Japanese` を使う。ゲーム本体の日本語フォルダは `Japanese (日本語)` だが、Mod では旧名の `Japanese` でも認識される（本テンプレートは `Japanese` を採用）。
- Keyed（C# から `"Key".Translate()` で使う文字列）:

```xml
<?xml version="1.0" encoding="utf-8"?>
<LanguageData>
  <MyMod_EnableFeature>機能を有効にする</MyMod_EnableFeature>
  <MyMod_EnableFeatureDesc>この機能をオンにします.</MyMod_EnableFeatureDesc>
  <MyMod_Multiplier>倍率: {0}</MyMod_Multiplier>
  <MyMod_Activated>{PAWN_labelShort}がウィジェットを起動しました.</MyMod_Activated>
</LanguageData>
```

- キーはゲーム全体で一意なので、必ず `MyMod_` を付ける。English と Japanese の両方に同じキーを用意する（無いキーは英語にフォールバックされるか、キー名がそのまま表示される）。
- DefInjected（Def の label や description などの翻訳。フォルダ名は Def の型名）:

```xml
<?xml version="1.0" encoding="utf-8"?>
<LanguageData>
  <MyMod_Widget.label>ウィジェット</MyMod_Widget.label>
  <MyMod_Widget.description>小さな機械部品です.</MyMod_Widget.description>
  <MyMod_Blade.tools.0.label>柄</MyMod_Blade.tools.0.label>
  <MyMod_Blade.tools.1.label>刃</MyMod_Blade.tools.1.label>
  <MyMod_Make_Widget.label>ウィジェットを作る</MyMod_Make_Widget.label>
  <MyMod_Make_Widget.jobString>ウィジェットを製作中</MyMod_Make_Widget.jobString>
</LanguageData>
```

- `TraitDef` は `MyMod_Tinkerer.degreeDatas.0.label`、`ThoughtDef` と `HediffDef` は `X.stages.0.label` のように、リストはインデックスで指定する。
- 日本語訳の文体、句読点、文章量、フレーバーの規則は `japanese-translation.md` に従う。
- 開発モードでは、メニューの翻訳ツール（Translation report など）で、欠けているキーを確認できる。

---

## 8. ビルドとデバッグ

### ターゲットフレームワーク（バージョン別）

| RimWorld | TargetFramework | 必要な SDK |
|---|---|---|
| 1.7 | `net10.0`（Krafs.Rimworld.Ref 1.7.x は net10.0 のみ） | .NET 10 SDK |
| 1.1〜1.6 | `net472` | .NET SDK（Linux/macOS では参照アセンブリのパッケージが必要な場合あり） |
| 1.0 | `net35` | — |

生成された csproj は、`RimWorldVersion` プロパティ（既定は最新）から `TargetFramework` と `Krafs.Rimworld.Ref` のバージョンを自動で選ぶ。**TargetFramework を手で書き換えないこと。**

### ビルド

```sh
# 1.7（既定）
dotnet build Source/MyMod.sln -c Release
# 1.6 向け
dotnet build Source/MyMod.sln -c Release -p:RimWorldVersion=1.6
```

- DLL の出力先は、そのバージョンのフォルダ（例: `1.7/Assemblies/`、`1.6/Assemblies/`）。LoadFolders.xml に、そのバージョンのブロックがあることを確認する。
- 参照は `Krafs.Rimworld.Ref` と `Lib.Harmony` 2.4.x（`ExcludeAssets="runtime"`）。
- **`<バージョン>/Assemblies/` には自分の DLL だけを置く。** `0Harmony.dll`、`Assembly-CSharp.dll`、`UnityEngine*.dll` が出力されていたら削除し、csproj を修正する（同梱するとゲームや他の Mod が壊れる）。
- 1.7 のビルドで「ターゲットの net10.0 がサポートされていない」という旨のエラーが出たら、.NET 10 SDK が入っていない（`dotnet --list-sdks` で確認）。
- 1.6 以前（net472）を Linux や macOS でビルドするとき、参照アセンブリが見つからないというエラーが出る場合は、`Microsoft.NETFramework.ReferenceAssemblies` パッケージを追加する。
- 1.7 では .NET BCL の private メンバーを publicize できない。リフレクションか `UnsafeAccessor` を使う（§5）。
- 動作確認には、Mod フォルダをゲームの `Mods/` に置くか、シンボリックリンクを張る（Steam 版なら `steamapps/common/RimWorld/Mods/`）。

### デバッグ

- 「オプション」→「開発モード」を有効にすると、デバッグログのウィンドウ、デバッグアクション（アイテムのスポーンやヘディフの付与など）、Def の確認ツールが使えるようになる。
- 起動オプション `-quicktest` を付けると、すぐにテスト用マップで始められる。
- XML の変更を反映するにはゲームの再起動が必要。DLL も同様。
- ゲーム内のデバッグログウィンドウ（開発モード）で、エラーの詳細とスタックトレースを確認するのが最も確実。
- Player.log の場所（**1.6 以前の Unity 版での場所**。1.7 で変わっている可能性があるので、見つからなければ設定・セーブフォルダの周辺を探す。前回のログは `Player-prev.log`）:
  - Windows: `%USERPROFILE%\AppData\LocalLow\Ludeon Studios\RimWorld by Ludeon Studios\Player.log`
  - Linux: `~/.config/unity3d/Ludeon Studios/RimWorld by Ludeon Studios/Player.log`
  - macOS: `~/Library/Logs/Ludeon Studios/RimWorld by Ludeon Studios/Player.log`

### よくあるエラーと原因

| ログ / 症状 | 原因と対処 |
|---|---|
| `Could not find type named MyMod.Xxx` | `Class=""` や `thingClass` などのクラス名か名前空間が誤っている。DLL がビルドされていない、または正しいバージョンの `Assemblies` に置かれていない。 |
| DLL の読み込みエラー（BadImageFormat や TypeLoad 系） | 別のバージョン向けにビルドした DLL を置いている（例: net472 の DLL を 1.7 フォルダに置いた）。`RimWorldVersion` を合わせてビルドし直す。 |
| `XML error: <foo> doesn't correspond to any field in type ThingDef` | フィールド名の綴り誤り、置く階層の誤り、別バージョンのフィールド名を使っている。 |
| `Could not resolve cross-reference: No Verse.ThingDef named X found` | 参照先の defName の誤り、DLC や Mod が無い（`MayRequire` を付ける）、参照先の Def の型が違う。 |
| defName の重複に関するエラー | 自分の Mod 内か、他の Mod と defName が重複している。プレフィックスを付ける。 |
| ピンクと黒の四角、`Could not load Texture2D at '...'` | `texPath` が誤っている（拡張子を付けた、大文字小文字の違い、`Textures/` から始めた）。Graphic_Multi で `_north` などが欠けている。 |
| `Patch operation Verse.PatchOperationXxx(...) failed` | XPath が0件にしか一致しない（defName の誤り、継承で引き継ぐフィールドを子で探している、対象の Mod が無い）。 |
| `Exception in ... StaticConstructorOnStartupUtility` | 静的コンストラクタ内の例外。DefOf のフィールド名の誤りや、Harmony パッチの対象が見つからないことが多い。 |
| `Config error in MyMod_X: ...` | Def の必須項目が無い（label や description など）、または値の矛盾。 |

---

## 9. よくある落とし穴チェックリスト

- [ ] すべての defName、`Name` 属性、Keyed のキーに `MyMod_` を付けたか
- [ ] About.xml の packageId に、ドットが含まれ、スペースが無く、一意になっているか
- [ ] `supportedVersions` と LoadFolders.xml に、対応する全バージョン（`1.7` など）があるか
- [ ] Harmony を使っているなら、`modDependencies` と `loadAfter` の両方に `brrainz.harmony` があるか
- [ ] 他の Mod や DLC の Def を参照するなら、`MayRequire` または `loadAfter` を付けたか
- [ ] `texPath` に拡張子が無く、`Textures/` 以下の相対パスで、大文字小文字が一致しているか
- [ ] Graphic_Multi 用の `_north`、`_east`、`_south` が揃っているか
- [ ] XML の自作クラスの指定が名前空間付き（`MyMod.Xxx`）になっているか
- [ ] comps を使う ThingDef の `thingClass` が ThingWithComps 系か。Tick を使うなら `tickerType` を指定したか
- [ ] DefOf のフィールド名が defName と完全に一致し、静的コンストラクタで `EnsureInitializedInCtor` を呼んでいるか
- [ ] Mod のコンストラクタで Def や DefOf にアクセスしていないか（`[StaticConstructorOnStartup]` で行う）
- [ ] テクスチャを、`[StaticConstructorOnStartup]` クラス以外（別スレッドなど）で読み込んでいないか
- [ ] 1.7 向けのコードで、MonoBehaviour、コルーチン、BCL の private メンバーの publicize に依存していないか
- [ ] バージョンごとに正しい `RimWorldVersion` でビルドし、DLL を対応するフォルダに出力したか
- [ ] 保存すべき状態を ExposeData で保存し、Reference と Deep を正しく使い分けているか
- [ ] 既存の Def の変更をパッチで行い、バニラのファイルをコピーして上書きしていないか
- [ ] パッチの XPath が継承前の XML に一致するか（親から引き継ぐフィールドは子に存在しない）
- [ ] `<バージョン>/Assemblies/` に自分の DLL 以外（0Harmony.dll など）が入っていないか
- [ ] English と Japanese の Keyed に同じキーが揃っているか
- [ ] 作業台を追加したなら、`Building_WorkTable`、`ITab_Bills`、WorkGiverDef の `fixedBillGiverDefs` を用意したか
- [ ] 研究の `researchViewX/Y` が既存の項目と重なっていないか
- [ ] 起動後のログに、自分の Mod 由来のエラーや警告が出ていないか
