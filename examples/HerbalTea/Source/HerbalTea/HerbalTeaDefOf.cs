using RimWorld;
using Verse;

namespace HerbalTea
{
    /// <summary>XML で定義した Def を C# から型安全に参照するためのクラス。フィールド名 = defName。</summary>
    [DefOf]
    public static class HerbalTeaDefOf
    {
        public static ThingDef HerbalTea_Tea;
        public static HediffDef HerbalTea_Relaxed;
        public static ThoughtDef HerbalTea_RelaxedMood;

        static HerbalTeaDefOf()
        {
            DefOfHelper.EnsureInitializedInCtor(typeof(HerbalTeaDefOf));
        }
    }
}
