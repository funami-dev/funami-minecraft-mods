package dev.funami.drone.client;

import dev.funami.drone.Drone;
import net.minecraft.client.resources.sounds.AbstractTickableSoundInstance;
import net.minecraft.client.resources.sounds.SoundInstance;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;

/** Rotorgeräusch: ein hoch gestimmtes Bienensummen, das mit dem Tempo heller wird. */
class DroneSound extends AbstractTickableSoundInstance {
	private final Drone drone;

	DroneSound(Drone drone) {
		super(SoundEvents.BEE_LOOP, SoundSource.PLAYERS, SoundInstance.createUnseededRandom());
		this.drone = drone;
		looping = true;
		delay = 0;
		tick();
	}

	@Override
	public void tick() {
		if (drone.isRemoved() || !drone.isFlying()) {
			stop();
			return;
		}

		x = drone.getX();
		y = drone.getY();
		z = drone.getZ();
		volume = drone.flownHere ? 0.15F : 0.5F;
		pitch = 1.5F + (float) Math.min(drone.lean.length(), 0.8) * 0.6F;
	}
}
