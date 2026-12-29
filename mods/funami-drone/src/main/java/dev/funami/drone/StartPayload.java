package dev.funami.drone;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.world.phys.Vec3;

/** Server an Client: Du steuerst jetzt diese Drohne. Sie steht genau hier, egal wo der Client sie gerade noch hingleiten lässt. */
public record StartPayload(int drone, Vec3 pos) implements CustomPacketPayload {
	public static final Type<StartPayload> TYPE = new Type<>(DroneMod.id("start"));
	public static final StreamCodec<RegistryFriendlyByteBuf, StartPayload> CODEC =
			StreamCodec.composite(ByteBufCodecs.VAR_INT, StartPayload::drone, Vec3.STREAM_CODEC, StartPayload::pos, StartPayload::new);

	@Override
	public Type<StartPayload> type() {
		return TYPE;
	}
}
