package dev.funami.mole;

/** Tageszeiten aus Sicht des Maulwurfs. */
public enum DayPhase {
	MORNING, DAY, EVENING, NIGHT;

	private static final int DAY_LENGTH = 24000;

	public static DayPhase at(long clockTime) {
		long time = Math.floorMod(clockTime, DAY_LENGTH);

		if (time < 1000 || time >= 23000) {
			return MORNING;
		} else if (time < 11500) {
			return DAY;
		} else if (time < 13000) {
			return EVENING;
		}

		return NIGHT;
	}

	/** Wahrscheinlichkeit, dass der Maulwurf in dieser Phase überhaupt herauskommt. */
	public float outsideChance() {
		return switch (this) {
			case NIGHT -> 1.0F;
			case MORNING, EVENING -> 0.05F;
			case DAY -> 0.0F;
		};
	}
}
