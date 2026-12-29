package dev.funami.drone;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.world.phys.Vec3;

/** Client an Server, einmal pro Tick: wo die Drohne jetzt ist. Der Client rechnet den Flug, damit das Bild nicht hinterherhinkt. */
public record FlyPayload(Vec3 pos, float yRot, float xRot, boolean sport, boolean crashed) implements CustomPacketPayload {
	public static final Type<FlyPayload> TYPE = new Type<>(DroneMod.id("fly"));
	public static final StreamCodec<RegistryFriendlyByteBuf, FlyPayload> CODEC = StreamCodec.composite(
			Vec3.STREAM_CODEC, FlyPayload::pos,
			ByteBufCodecs.FLOAT, FlyPayload::yRot,
			ByteBufCodecs.FLOAT, FlyPayload::xRot,
			ByteBufCodecs.BOOL, FlyPayload::sport,
			ByteBufCodecs.BOOL, FlyPayload::crashed,
			FlyPayload::new);

	@Override
	public Type<FlyPayload> type() {
		return TYPE;
	}
}
