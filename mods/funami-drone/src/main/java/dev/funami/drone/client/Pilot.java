package dev.funami.drone.client;

import dev.funami.drone.Drone;
import dev.funami.drone.DroneMod;
import dev.funami.drone.FlyPayload;
import dev.funami.drone.StartPayload;
import dev.funami.drone.StopPayload;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.minecraft.client.CameraType;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Options;
import net.minecraft.client.player.ClientInput;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.phys.Vec3;

/** Die eigene Fernsteuerung: Kamera umschalten, Tasten lesen, Drohne bewegen. */
public final class Pilot {
	private static final double SPEED = 0.4;
	private static final double SPORT_SPEED = 0.8;
	private static final double CLIMB_SPEED = 0.35;
	private static final double RETURN_SPEED = 0.5;
	private static final double LANDING_SPEED = 0.15;
	/** Wie schnell die Drohne auf die Tasten reagiert, 1 = sofort. */
	private static final double RESPONSE = 0.18;
	/** Wer schneller als das gegen etwas fliegt, stürzt ab. Geht nur im Sportmodus. */
	private static final double CRASH_SPEED = 0.55;
	/** So hoch über dem Spieler fliegt sie zurück. */
	private static final double RETURN_HEIGHT = 4.0;
	/** Ab hier (Anteil der Reichweite) darf man nach verlorenem Signal wieder selbst steuern. */
	private static final double REGAIN_SIGNAL = 0.9;

	private static Drone drone;
	private static LocalPlayer player;
	private static ClientInput playerInput;
	private static CameraType cameraType;
	private static int hotbarSlot;
	private static Vec3 velocity = Vec3.ZERO;
	private static Vec3 stick = Vec3.ZERO;
	private static boolean sport;
	private static boolean returning;
	private static boolean lostSignal;
	private static int dodgeTicks;
	private static int flightTicks;
	private static float lastHealth;

	private Pilot() {
	}

	public static boolean isActive() {
		return drone != null;
	}

	/** Mausbewegungen drehen die Kamera der Drohne statt den Spieler. */
	public static void turn(double x, double y) {
		drone.turn(x, y);
	}

	static Drone drone() {
		return drone;
	}

	static boolean isReturning() {
		return returning;
	}

	static boolean isSport() {
		return sport;
	}

	static boolean hasLostSignal() {
		return lostSignal;
	}

	static double distance() {
		return drone.position().distanceTo(player.position());
	}

	static double heightAbovePlayer() {
		return drone.getY() - player.getY();
	}

	static double speed() {
		return velocity.length() * 20.0;
	}

	/** Bei kleiner Sichtweite kürzer, sonst flöge man in nicht geladene Chunks. */
	static double range() {
		int visible = Minecraft.getInstance().options.getEffectiveRenderDistance() * 16 - 16;
		return Mth.clamp(visible, 16, Drone.RANGE);
	}

	static void start(Minecraft client, StartPayload start) {
		stop(client, false);

		if (client.player == null || client.level == null || !(client.level.getEntity(start.drone()) instanceof Drone target)) {
			ClientPlayNetworking.send(new StopPayload());
			return;
		}

		drone = target;
		drone.takeOver(start.pos());
		player = client.player;
		playerInput = player.input;
		player.input = new ClientInput();
		cameraType = client.options.getCameraType();
		hotbarSlot = player.getInventory().getSelectedSlot();
		client.options.setCameraType(CameraType.FIRST_PERSON);
		client.setCameraEntity(drone);
		velocity = Vec3.ZERO;
		stick = Vec3.ZERO;
		sport = false;
		returning = false;
		lostSignal = false;
		dodgeTicks = 0;
		flightTicks = 0;
		lastHealth = player.getHealth();
	}

	private static void stop(Minecraft client, boolean tellServer) {
		if (drone == null) {
			return;
		}

		drone.flownHere = false;
		player.input = playerInput;

		if (client.player != null) {
			client.setCameraEntity(client.player);
		}

		client.options.setCameraType(cameraType);
		drone = null;
		player = null;
		playerInput = null;

		if (tellServer && client.getConnection() != null) {
			ClientPlayNetworking.send(new StopPayload());
		}
	}

	// ---------------------------------------------------------------- Tasten

	/** Läuft vor Minecrafts eigener Tastenabfrage, damit der Spieler beim Fliegen nichts abbaut, benutzt oder wegwirft. */
	static void readControls(Minecraft client) {
		if (drone == null) {
			return;
		}

		Options options = client.options;
		boolean leave = drainClicks(options.keyUse);
		drainClicks(options.keyAttack);
		drainClicks(options.keyPickItem);
		drainClicks(options.keyDrop);
		drainClicks(options.keySwapOffhand);
		drainClicks(options.keyInventory);
		drainClicks(options.keyTogglePerspective);

		for (KeyMapping slot : options.keyHotbarSlots) {
			drainClicks(slot);
		}

		// Das Mausrad wechselt den Slot ohne Taste
		player.getInventory().setSelectedSlot(hotbarSlot);
		options.keyUse.setDown(false);
		options.keyAttack.setDown(false);

		// Der Klick, der den Flug gestartet hat, soll ihn nicht gleich wieder beenden.
		if (shouldEnd(client) || leave && flightTicks > 5) {
			stop(client, true);
			return;
		}

		double forward = axis(options.keyUp, options.keyDown);
		double left = axis(options.keyLeft, options.keyRight);
		double up = axis(options.keyJump, options.keyShift);
		stick = new Vec3(left, up, forward);
		sport = options.keySprint.isDown() && !returning;

		if (drainClicks(DroneModClient.RETURN_KEY)) {
			returning = !returning || lostSignal;
		} else if (returning && !lostSignal && stick.lengthSqr() > 0.0) {
			returning = false;
		}
	}

	private static boolean shouldEnd(Minecraft client) {
		boolean hurt = player.getHealth() < lastHealth;
		lastHealth = player.getHealth();
		boolean holdsController = player.getMainHandItem().is(DroneMod.CONTROLLER) || player.getOffhandItem().is(DroneMod.CONTROLLER);
		// Der Server meldet den Piloten kurz nach dem Start. Danach heißt "kein Pilot": Er hat den Flug beendet.
		boolean dismissed = flightTicks > 40 && !drone.isFlownBy(player);

		return hurt || dismissed || !holdsController || drone.isRemoved() || !player.isAlive()
				|| client.player != player || client.level != drone.level();
	}

	private static boolean drainClicks(KeyMapping key) {
		boolean clicked = false;

		while (key.consumeClick()) {
			clicked = true;
		}

		return clicked;
	}

	private static double axis(KeyMapping positive, KeyMapping negative) {
		return (positive.isDown() ? 1.0 : 0.0) - (negative.isDown() ? 1.0 : 0.0);
	}

	// ---------------------------------------------------------------- Fliegen

	static void fly(Minecraft client) {
		if (drone == null || client.isPaused()) {
			return;
		}

		if (drone.isRemoved() || client.level != drone.level()) {
			stop(client, true);
			return;
		}

		flightTicks++;
		updateSignal();

		boolean empty = drone.getCharge() <= 0;
		Vec3 wish = empty ? new Vec3(0.0, -LANDING_SPEED, 0.0) : returning ? wayHome() : wishFromStick();
		velocity = velocity.lerp(wish, RESPONSE);

		Vec3 before = drone.position();
		Vec3 wanted = velocity;
		drone.move(MoverType.SELF, wanted);
		velocity = drone.position().subtract(before);

		double impact = wanted.subtract(velocity).horizontalDistance();
		boolean crashed = impact > CRASH_SPEED || drone.touchesLiquid();

		if (returning && drone.horizontalCollision) {
			dodgeTicks = 15;
		}

		ClientPlayNetworking.send(new FlyPayload(drone.position(), drone.getYRot(), drone.getXRot(), sport, crashed));

		boolean landed = drone.onGround() && (empty || returning && isHome());

		if (crashed || landed) {
			stop(client, !crashed);
		}
	}

	private static void updateSignal() {
		double signal = distance() / range();

		if (signal >= 1.0) {
			lostSignal = true;
			returning = true;
		} else if (signal < REGAIN_SIGNAL) {
			lostSignal = false;
		}
	}

	private static Vec3 wishFromStick() {
		Vec3 level = new Vec3(stick.x, 0.0, stick.z).normalize().scale(sport ? SPORT_SPEED : SPEED);
		return level.yRot(-drone.getYRot() * Mth.DEG_TO_RAD).add(0.0, stick.y * CLIMB_SPEED, 0.0);
	}

	private static Vec3 toPlayer() {
		return player.position().subtract(drone.position());
	}

	private static boolean isHome() {
		return toPlayer().horizontalDistance() < 3.0;
	}

	/** Erst über den Spieler, bei Hindernissen darüber hinweg, dann zwei Blöcke neben ihm landen. */
	private static Vec3 wayHome() {
		Vec3 way = toPlayer();
		double distance = way.horizontalDistance();

		if (distance < 2.0) {
			return new Vec3(0.0, -LANDING_SPEED * 1.5, 0.0);
		}

		Vec3 ahead = way.horizontal().normalize().scale(Math.min(RETURN_SPEED, distance * 0.1));

		if (dodgeTicks > 0) {
			dodgeTicks--;
			return new Vec3(0.0, CLIMB_SPEED, 0.0);
		}

		double up = Mth.clamp((way.y + RETURN_HEIGHT) * 0.1, 0.0, CLIMB_SPEED);
		return ahead.add(0.0, up, 0.0);
	}
}
