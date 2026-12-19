using UnityEngine;
using Verse;

namespace HerbalTea
{
    /// <summary>Mod のエントリポイント。ゲーム起動時（Def 読み込み前）に生成されます。</summary>
    public class HerbalTeaMod : Mod
    {
        public static HerbalTeaSettings Settings;

        public HerbalTeaMod(ModContentPack content) : base(content)
        {
            Settings = GetSettings<HerbalTeaSettings>();
        }

        public override void DoSettingsWindowContents(Rect inRect)
        {
            Settings.DoWindowContents(inRect);
        }

        public override string SettingsCategory() => "Herbal Tea";

        /// <summary>設定ウィンドウを閉じたときに呼ばれる。保存と同時に Def へ反映する。</summary>
        public override void WriteSettings()
        {
            base.WriteSettings();
            HerbalTeaStartup.ApplySettings();
        }
    }

    /// <summary>全 Def の読み込み完了後に一度だけ実行されます。</summary>
    [StaticConstructorOnStartup]
    public static class HerbalTeaStartup
    {
        static HerbalTeaStartup()
        {
            ApplySettings();
        }

        /// <summary>Mod 設定の値を ThoughtDef / HediffDef に書き込む。</summary>
        public static void ApplySettings()
        {
            var settings = HerbalTeaMod.Settings;
            if (settings == null)
            {
                return;
            }

            var thought = HerbalTeaDefOf.HerbalTea_RelaxedMood;
            if (thought?.stages != null && thought.stages.Count > 0)
            {
                thought.stages[0].baseMoodEffect = settings.moodBonus;
            }

            var hediff = HerbalTeaDefOf.HerbalTea_Relaxed;
            if (hediff?.stages != null && hediff.stages.Count > 0)
            {
                hediff.stages[0].restFallFactor = settings.restFallFactor;
            }
        }
    }
}
