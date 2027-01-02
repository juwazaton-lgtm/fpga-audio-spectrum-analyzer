// 24-bit left-channel receiver. All inputs are sampled in the BCLK domain.
module i2s_rx (
    input  wire               bclk,
    input  wire               rst_n,
    input  wire               ws,
    input  wire               sd,
    output reg signed [23:0]  pcm_data,
    output reg                sample_valid
);
    reg ws_prev, have_ws;
    reg [4:0] remaining;
    reg [23:0] shift_reg;

    always @(posedge bclk) begin
        if (!rst_n) begin
            ws_prev      <= 1'b0;
            have_ws      <= 1'b0;
            remaining    <= 5'd0;
            shift_reg    <= 24'd0;
            pcm_data     <= 24'sd0;
            sample_valid <= 1'b0;
        end else begin
            ws_prev      <= ws;
            have_ws      <= 1'b1;
            sample_valid <= 1'b0;

            if (ws) begin
                // Right slot or premature end of an incomplete left word.
                remaining <= 5'd0;
            end else if (have_ws && ws_prev) begin
                // WS fell. This bit still belongs to the previous slot.
                remaining <= 5'd24;
                shift_reg <= 24'd0;
            end else if (remaining != 0) begin
                shift_reg <= {shift_reg[22:0], sd};
                remaining <= remaining - 5'd1;
                if (remaining == 5'd1) begin
                    // Include the current LSB before the nonblocking update.
                    pcm_data     <= {shift_reg[22:0], sd};
                    sample_valid <= 1'b1;
                end
            end
        end
    end
endmodule
