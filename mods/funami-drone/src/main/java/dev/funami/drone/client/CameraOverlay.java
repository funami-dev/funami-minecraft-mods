package dev.funami.drone.client;

import java.util.Random;

import dev.funami.drone.Drone;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.network.chat.Component;
import net.minecraft.util.Mth;

/** Das Bild auf dem Controller: Rahmen, Akku, Signal und Flugdaten. Bei schwachem Signal rauscht es. */
final class CameraOverlay {
	private static final int WHITE = 0xFFFFFFFF;
	private static final int DIM = 0x80FFFFFF;
	private static final int RED = 0xFFFF5555;
	private static final int GREEN = 0xFF55FF55;
	private static final int YELLOW = 0xFFFFFF55;
	private static final int SHADE = 0x60000000;

	private static final int MARGIN = 12;
	private static final int CORNER = 18;
	private static final int LOW_BATTERY = 15;
	/** Ab diesem Anteil der Reichweite beginnt das Rauschen. */
	private static final double NOISE_START = 0.75;

	private static final Random RANDOM = new Random();

	private CameraOverlay() {
	}

	static void draw(GuiGraphicsExtractor graphics, DeltaTracker deltaTracker) {
		if (!Pilot.isActive()) {
			return;
		}

		Font font = Minecraft.getInstance().font;
		int width = graphics.guiWidth();
		int height = graphics.guiHeight();
		boolean blink = System.currentTimeMillis() / 500 % 2 == 0;

		drawNoise(graphics, width, height);
		drawFrame(graphics, width, height);

		// Oben links: Aufnahme und Modus
		int left = MARGIN + 6;
		int top = MARGIN + 6;

		if (blink) {
			graphics.fill(left, top + 1, left + 6, top + 7, RED);
		}

		graphics.text(font, "REC", left + 10, top, WHITE);

		if (Pilot.isSport()) {
			graphics.text(font, Component.translatable("funami-drone.hud.sport"), left, top + 12, YELLOW);
		}

		// Oben rechts: Akku und Signal
		int right = width - MARGIN - 6;
		int percent = Drone.percent(Pilot.drone().getCharge());
		int batteryColor = percent <= LOW_BATTERY ? RED : percent <= 40 ? YELLOW : GREEN;
		graphics.outline(right - 24, top, 22, 9, WHITE);
		graphics.fill(right - 2, top + 3, right, top + 6, WHITE);
		graphics.fill(right - 22, top + 2, right - 22 + Mth.ceil(18 * percent / 100.0F), top + 7, batteryColor);
		String charge = percent + "%";
		graphics.text(font, charge, right - 28 - font.width(charge), top + 1, batteryColor);

		double signal = 1.0 - Pilot.distance() / Pilot.range();
		int bars = Pilot.hasLostSignal() ? 0 : Mth.clamp(Mth.ceil(signal * 5.0), 1, 4);

		for (int i = 0; i < 4; i++) {
			int x = right - 16 + i * 4;
			graphics.fill(x, top + 23 - 2 * (i + 1), x + 3, top + 23, i < bars ? WHITE : DIM);
		}

		// Unten: Flugdaten
		int bottom = height - MARGIN - 14;
		graphics.text(font, Component.translatable("funami-drone.hud.height", Math.round(Pilot.heightAbovePlayer())), left, bottom - 11, WHITE);
		graphics.text(font, Component.translatable("funami-drone.hud.distance", Math.round(Pilot.distance())), left, bottom, WHITE);
		Component speed = Component.translatable("funami-drone.hud.speed", Math.round(Pilot.speed() * 3.6));
		graphics.text(font, speed, right - font.width(speed), bottom, WHITE);

		// Fadenkreuz
		graphics.fill(width / 2 - 5, height / 2, width / 2 + 6, height / 2 + 1, DIM);
		graphics.fill(width / 2, height / 2 - 5, width / 2 + 1, height / 2 + 6, DIM);

		Component message = message(percent);

		if (message != null && (blink || !Pilot.hasLostSignal())) {
			int half = font.width(message) / 2 + 4;
			graphics.fill(width / 2 - half, top - 2, width / 2 + half, top + 11, SHADE);
			graphics.centeredText(font, message, width / 2, top + 1, Pilot.isReturning() && !Pilot.hasLostSignal() ? WHITE : RED);
		}
	}

	private static Component message(int percent) {
		if (percent <= 0) {
			return Component.translatable("funami-drone.hud.landing");
		} else if (Pilot.hasLostSignal()) {
			return Component.translatable("funami-drone.hud.lost");
		} else if (Pilot.isReturning()) {
			return Component.translatable("funami-drone.hud.returning");
		} else if (percent <= LOW_BATTERY) {
			return Component.translatable("funami-drone.hud.low");
		}

		return null;
	}

	private static void drawFrame(GuiGraphicsExtractor graphics, int width, int height) {
		int right = width - MARGIN;
		int bottom = height - MARGIN;

		for (int x : new int[] {MARGIN, right - CORNER}) {
			graphics.fill(x, MARGIN, x + CORNER, MARGIN + 1, WHITE);
			graphics.fill(x, bottom - 1, x + CORNER, bottom, WHITE);
		}

		for (int y : new int[] {MARGIN, bottom - CORNER}) {
			graphics.fill(MARGIN, y, MARGIN + 1, y + CORNER, WHITE);
			graphics.fill(right - 1, y, right, y + CORNER, WHITE);
		}
	}

	private static void drawNoise(GuiGraphicsExtractor graphics, int width, int height) {
		double strength = Mth.clamp((Pilot.distance() / Pilot.range() - NOISE_START) / (1.0 - NOISE_START), 0.0, 1.0);
		int specks = (int) (strength * 500);

		for (int i = 0; i < specks; i++) {
			int x = RANDOM.nextInt(width);
			int y = RANDOM.nextInt(height);
			int grey = 60 + RANDOM.nextInt(180);
			graphics.fill(x, y, x + 2 + RANDOM.nextInt(14), y + 1 + RANDOM.nextInt(2), 0x90000000 | grey << 16 | grey << 8 | grey);
		}
	}
}
