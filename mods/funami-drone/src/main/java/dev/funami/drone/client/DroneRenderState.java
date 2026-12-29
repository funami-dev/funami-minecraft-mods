package dev.funami.drone.client;

import net.minecraft.client.renderer.entity.state.EntityRenderState;

public class DroneRenderState extends EntityRenderState {
	public boolean flying;
	public float yRot;
	public float cameraPitch;
	/** Neigung nach vorne und zur Seite in Grad. */
	public float leanForward;
	public float leanSide;
}
