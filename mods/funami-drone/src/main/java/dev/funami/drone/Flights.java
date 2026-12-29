package dev.funami.drone;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.phys.Vec3;

/** Serverseite: wer gerade welche Drohne fliegt. */
final class Flights {
	/** So weit reicht das Signal. Etwas Luft darüber, weil die Drohne beim Umkehren noch ausrollt. */
	private static final double HARD_LIMIT = Drone.RANGE + 15.0;
	/** Schneller kann keine Drohne sein, auch nicht im Sportmodus. */
	private static final double MAX_STEP = 1.5;
	private static final int TIMEOUT = 100;

	private static final Map<UUID, Flight> FLIGHTS = new HashMap<>();

	private Flights() {
	}

	/** Startet die nächste eigene Drohne in Reichweite. */
	static void start(ServerPlayer player) {
		Drone drone = player.level()
				.getEntitiesOfClass(Drone.class, player.getBoundingBox().inflate(Drone.RANGE),
						d -> d.isOwnedBy(player) && d.distanceTo(player) <= Drone.RANGE)
				.stream()
				.min((a, b) -> Double.compare(a.distanceToSqr(player), b.distanceToSqr(player)))
				.orElse(null);

		if (drone == null) {
			player.sendOverlayMessage(Component.translatable("funami-drone.message.none"));
		} else if (drone.getCharge() <= 0) {
			player.sendOverlayMessage(Component.translatable("funami-drone.message.empty"));
		} else {
			stop(player);
			FLIGHTS.put(player.getUUID(), new Flight(player, drone));
			drone.setPilot(player);
			ServerPlayNetworking.send(player, new StartPayload(drone.getId(), drone.position()));
		}
	}

	static void stop(ServerPlayer player) {
		Flight flight = FLIGHTS.remove(player.getUUID());

		if (flight != null) {
			flight.drone.setPilot(null);
		}
	}

	static void fly(ServerPlayer player, FlyPayload payload) {
		Flight flight = FLIGHTS.get(player.getUUID());

		if (flight == null) {
			return;
		}

		flight.idleTicks = 0;
		Drone drone = flight.drone;
		Vec3 pos = payload.pos();
		boolean plausible = Double.isFinite(pos.lengthSqr()) && Float.isFinite(payload.yRot()) && Float.isFinite(payload.xRot())
				&& pos.distanceToSqr(drone.position()) <= MAX_STEP * MAX_STEP
				&& pos.distanceToSqr(player.position()) <= HARD_LIMIT * HARD_LIMIT
				&& player.level().noCollision(drone, drone.getBoundingBox().move(pos.subtract(drone.position())).deflate(0.01));

		if (!plausible) {
			stop(player);
			return;
		}

		drone.setPos(pos);
		drone.setYRot(Mth.wrapDegrees(payload.yRot()));
		drone.setXRot(Mth.clamp(payload.xRot(), -90.0F, 90.0F));
		drone.setCharge(drone.getCharge() - (payload.sport() ? 2 : 1));

		if (payload.crashed()) {
			drone.crash(player.level());
			stop(player);
		}
	}

	static void tick() {
		FLIGHTS.values().removeIf(flight -> {
			boolean over = flight.drone.isRemoved()
					|| flight.player.isRemoved()
					|| !flight.player.isAlive()
					|| flight.player.level() != flight.drone.level()
					|| !holdsController(flight.player)
					|| ++flight.idleTicks > TIMEOUT;

			if (over) {
				flight.drone.setPilot(null);
			}

			return over;
		});
	}

	static void clear() {
		FLIGHTS.clear();
	}

	static boolean holdsController(Player player) {
		return player.getMainHandItem().is(DroneMod.CONTROLLER) || player.getOffhandItem().is(DroneMod.CONTROLLER);
	}

	private static final class Flight {
		final ServerPlayer player;
		final Drone drone;
		int idleTicks;

		Flight(ServerPlayer player, Drone drone) {
			this.player = player;
			this.drone = drone;
		}
	}
}
