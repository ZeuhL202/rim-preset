using UnityEngine;
using Verse;

namespace HerbalTea
{
    /// <summary>Mod 設定。値は ExposeData でセーブされます（ゲームのセーブとは別の設定ファイル）。</summary>
    public class HerbalTeaSettings : ModSettings
    {
        public const int DefaultMoodBonus = 4;
        public const float DefaultRestFallFactor = 0.85f;

        /// <summary>リラックス中の気分ボーナス（ThoughtDef の baseMoodEffect）。</summary>
        public int moodBonus = DefaultMoodBonus;

        /// <summary>リラックス中の休息の減少倍率（HediffStage.restFallFactor）。1 未満で疲れにくくなる。</summary>
        public float restFallFactor = DefaultRestFallFactor;

        public override void ExposeData()
        {
            base.ExposeData();
            Scribe_Values.Look(ref moodBonus, "moodBonus", DefaultMoodBonus);
            Scribe_Values.Look(ref restFallFactor, "restFallFactor", DefaultRestFallFactor);
        }

        public void DoWindowContents(Rect inRect)
        {
            var listing = new Listing_Standard();
            listing.Begin(inRect);

            listing.Label("HerbalTea_Settings_MoodBonus".Translate(moodBonus));
            moodBonus = Mathf.RoundToInt(listing.Slider(moodBonus, 1f, 10f));
            listing.Gap();

            listing.Label("HerbalTea_Settings_RestFall".Translate(restFallFactor.ToStringPercent()));
            restFallFactor = listing.Slider(restFallFactor, 0.5f, 1f);
            listing.Gap();

            listing.Label("HerbalTea_Settings_Note".Translate());
            listing.Gap();

            if (listing.ButtonText("HerbalTea_Settings_Reset".Translate()))
            {
                moodBonus = DefaultMoodBonus;
                restFallFactor = DefaultRestFallFactor;
            }

            listing.End();
        }
    }
}
